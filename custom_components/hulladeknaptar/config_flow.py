"""Setup in the UI: the town, then the street and the districts where they matter; the reminders are options."""

from __future__ import annotations

import asyncio
from collections.abc import Collection, Mapping
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    FileSelector,
    FileSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .bill import Bill, BillError, add_bill, read_pdf
from .calendar_file import sort_key
from .const import (
    CONF_BILL,
    CONF_BILLS,
    CONF_DISTRICT,
    CONF_EVENING,
    CONF_EVENING_TIME,
    CONF_MORNING,
    CONF_MORNING_TIME,
    CONF_STREET,
    CONF_TARGETS,
    CONF_TOWN,
    DEFAULT_OPTIONS,
    DOMAIN,
    PAGE,
    SZELEKTIV_LIST,
)
from .coordinator import async_load_bills, async_save_bills
from .providers import SOURCES, CalendarSource, async_get
from .schedule import Place, Question, YearCalendar

REMINDERS = vol.Schema(
    {
        vol.Required(CONF_EVENING): BooleanSelector(),
        vol.Required(CONF_EVENING_TIME): TimeSelector(),
        vol.Required(CONF_MORNING): BooleanSelector(),
        vol.Required(CONF_MORNING_TIME): TimeSelector(),
        vol.Optional(CONF_TARGETS): EntitySelector(EntitySelectorConfig(domain="notify", multiple=True)),
    }
)


def _before(out_by: str) -> str:
    """The time of the morning reminder to offer: a quarter of an hour before the bins have to be out."""
    return (datetime.strptime(out_by, "%H:%M") - timedelta(minutes=15)).strftime("%H:%M:%S")


def _choice(field: str, options: Collection[str], labels: Mapping[str, str] | None = None) -> vol.Schema:
    """A short list or a search field.

    Not required for the form, because the frontend would choose the first one by itself, and the search field takes any
    text: the steps check the answer.
    """
    shown = [SelectOptionDict(value=option, label=(labels or {}).get(option, option)) for option in options]
    if len(options) < 5:
        config = SelectSelectorConfig(options=shown, mode=SelectSelectorMode.LIST)
    else:
        config = SelectSelectorConfig(options=shown, mode=SelectSelectorMode.DROPDOWN, custom_value=True)
    return vol.Schema({vol.Optional(field): SelectSelector(config)})


class HulladekConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a place."""

    VERSION = 1

    def __init__(self) -> None:
        """Start empty."""
        self._towns: dict[str, list[CalendarSource]] = {}  # the sources of each, the preferred one first
        self._missing: list[str] = []  # the online sources that are not available now
        self._source: CalendarSource
        self._calendar: YearCalendar
        self._town = ""
        self._street: str | None = None
        self._districts: list[str] = []
        self._questions: list[Question] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """The reminders."""
        return OptionsFlow()

    async def _load_towns(self) -> None:
        sources = [async_get(self.hass, key) for key in SOURCES]
        await asyncio.gather(*(source.async_check() for source in sources))
        self._missing = [source.name for source in sources if source.online and not source.towns()]
        for source in sources:
            for town in source.towns():
                self._towns.setdefault(town, []).append(source)

    async def _choose_town(self, town: str) -> str | None:
        """Use the first source that can tell the days of the town. What went wrong with the preferred one, if none can."""
        problems = []
        for source in self._towns[town]:
            if problem := await source.async_prepare(town):
                problems.append(problem)
                continue
            self._town, self._source, self._calendar = town, source, source.towns()[town]
            return None
        return problems[0]

    @property
    def _place(self) -> Place:
        return Place(self._town, self._street, tuple(self._districts), self._source.key, self._source.slug)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The town."""
        errors = {}
        if not self._towns:
            await self._load_towns()
            if self._missing:
                errors["base"] = "unavailable"
        if user_input is not None and user_input.get(CONF_TOWN) not in self._towns:
            errors[CONF_TOWN] = "not_in_list"
        elif user_input is not None and (problem := await self._choose_town(user_input[CONF_TOWN])):
            errors["base"] = problem
        elif user_input is not None:
            if not self._calendar.streets(self._town):
                return await self._ask_districts()
            return await (self.async_step_street() if self._calendar.street_required else self.async_step_street_or_district())
        return self.async_show_form(
            step_id="user",
            data_schema=_choice(CONF_TOWN, sorted(self._towns, key=sort_key)),
            errors=errors,
            description_placeholders={"page": PAGE, "szelektiv": SZELEKTIV_LIST, "missing": ", ".join(self._missing)},
        )

    async def async_step_street(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The street, in the towns with districts."""
        streets = self._calendar.streets(self._town)
        errors = {}
        street = (user_input or {}).get(CONF_STREET) or None
        if user_input is not None and street not in (streets if self._calendar.street_required else [None, *streets]):
            errors[CONF_STREET] = "not_in_list"
        elif user_input is not None:
            self._street = street
            return await self._ask_districts()
        return self.async_show_form(
            step_id="street" if self._calendar.street_required else "street_or_district",
            data_schema=_choice(CONF_STREET, streets),
            errors=errors,
            description_placeholders={"town": self._town},
        )

    async def async_step_street_or_district(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The same, where the street may be left empty; only the text of the form differs."""
        return await self.async_step_street(user_input)

    async def _ask_districts(self) -> ConfigFlowResult:
        self._districts = []
        self._questions = self._calendar.questions(self._town, self._street)
        return await self._next_question()

    async def _next_question(self) -> ConfigFlowResult:
        if len(self._districts) < len(self._questions):
            return await self.async_step_district()
        await self.async_set_unique_id(self._place.unique_id)
        self._abort_if_unique_id_configured()
        return await self.async_step_reminders()

    async def async_step_district(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What the street does not decide: once for each way the town is divided."""
        question = self._questions[len(self._districts)]
        errors = {}
        if user_input is not None and user_input.get(CONF_DISTRICT) not in question.districts:
            errors[CONF_DISTRICT] = "not_in_list"
        elif user_input is not None:
            self._districts.append(user_input[CONF_DISTRICT])
            return await self._next_question()
        return self.async_show_form(
            step_id="district",
            data_schema=_choice(CONF_DISTRICT, question.districts, question.districts),
            errors=errors,
            description_placeholders={"about": question.about},
        )

    async def async_step_reminders(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """When and where to remind."""
        if user_input is not None:
            place = self._place
            return self.async_create_entry(title=place.name, data=place.as_data(), options={**DEFAULT_OPTIONS, **user_input})
        out_by = self._source.out_by(self._place)
        return self.async_show_form(
            step_id="reminders",
            data_schema=self.add_suggested_values_to_schema(REMINDERS, {**DEFAULT_OPTIONS, CONF_MORNING_TIME: _before(out_by)}),
            description_placeholders={"out_by": out_by},
        )


def _read_upload(hass: HomeAssistant, file_id: str, town: str) -> Bill:
    """Read the uploaded bill; Home Assistant deletes the PDF at the end."""
    with process_uploaded_file(hass, file_id) as path:
        return read_pdf(path, town)


def _forint(amount: int) -> str:
    return f"{amount:,}\u00a0Ft".replace(",", "\u00a0")


class OptionsFlow(OptionsFlowWithReload):
    """Change the reminders, add and delete bills."""

    _bill: Bill

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """What to do."""
        bills = await async_load_bills(self.hass, self.config_entry.entry_id)
        return self.async_show_menu(step_id="init", menu_options=["reminders", "bill", *(["delete_bills"] if bills else [])])

    async def async_step_reminders(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """When and where to remind."""
        if user_input is not None:
            return self.async_create_entry(data={CONF_TARGETS: [], **user_input})
        current = {**DEFAULT_OPTIONS, **self.config_entry.options}
        place = Place.from_data(self.config_entry.data)
        return self.async_show_form(
            step_id="reminders",
            data_schema=self.add_suggested_values_to_schema(REMINDERS, current),
            description_placeholders={"out_by": async_get(self.hass, place.source).out_by(place)},
        )

    async def async_step_bill(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the PDF."""
        errors = {}
        if user_input is not None:
            town = self.config_entry.data[CONF_TOWN]
            try:
                self._bill = await self.hass.async_add_executor_job(_read_upload, self.hass, user_input[CONF_BILL], town)
            except BillError as err:
                errors[CONF_BILL] = err.key
            except ValueError:  # the uploaded file is not there any more
                errors[CONF_BILL] = "upload_failed"
            else:
                return await self.async_step_confirm()
        return self.async_show_form(
            step_id="bill",
            data_schema=vol.Schema({vol.Required(CONF_BILL): FileSelector(FileSelectorConfig(accept=".pdf,application/pdf"))}),
            errors=errors,
        )

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show what was read, and save it."""
        bill = self._bill
        if user_input is not None:
            entry_id = self.config_entry.entry_id
            await async_save_bills(self.hass, entry_id, add_bill(await async_load_bills(self.hass, entry_id), bill))
            self.hass.config_entries.async_schedule_reload(entry_id)
            return await self.async_step_saved()
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders={
                "period": f"{bill.start} – {bill.end}",
                "count": str(bill.count),
                "litres": str(bill.litres),
                "price": bill.unit_price.replace(".", ","),
                "gross": _forint(bill.gross),
                "payable": _forint(bill.payable),
                "due": str(bill.due),
            },
        )

    async def async_step_saved(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Go on with the next bill, or finish."""
        return self.async_show_menu(step_id="saved", menu_options=["bill", "finish"])

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The bills are saved already."""
        return self.async_abort(reason="bills_saved")

    async def async_step_delete_bills(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the bills to delete."""
        entry_id = self.config_entry.entry_id
        bills = await async_load_bills(self.hass, entry_id)
        if user_input is not None:
            chosen = user_input.get(CONF_BILLS, [])
            await async_save_bills(self.hass, entry_id, [b for b in bills if b.start.isoformat() not in chosen])
            self.hass.config_entries.async_schedule_reload(entry_id)
            return self.async_abort(reason="bills_deleted")
        options = [
            SelectOptionDict(value=b.start.isoformat(), label=f"{b.start} – {b.end} · {_forint(b.gross)}")
            for b in reversed(bills)
        ]
        config = SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
        return self.async_show_form(
            step_id="delete_bills", data_schema=vol.Schema({vol.Optional(CONF_BILLS): SelectSelector(config)})
        )
