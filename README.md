# Hulladéknaptár – Home Assistant

Hulladéknaptár a Home Assistantban: mikor és mit visznek legközelebb, emlékeztetővel és kártyával. Szinte egész Pest
megyében és több mint ötven Heves, Nógrád és Jász-Nagykun-Szolnok megyei településen működik, a naptárt magától frissíti. Ha feltöltöd a MOHU számládat, azt is megmutatja, mennyi lesz a következő.

![A kártya sötét és világos témával](docs/card.webp)

## Hol működik?

241 településen. A naptár négyféle helyről jöhet, a beállításnál ezzel nem kell foglalkoznod:

| Forrás | Települések | Meddig lát előre? |
|---|---|---|
| [VERTIKAL Group](https://ugyfelszolgalat-vertikalgroup.hu/hulladeknaptar), élőben | 20 település | egész évre |
| [MOHU Budapest](https://mohubudapest.hu/hulladeknaptar-budaors), élőben | **Budaörs** | nagyjából öt hétre |
| [Szelektív Nonprofit Kft.](https://szelektivkft.hu/telepulesek), élőben, a PDF-jeiből | 76 település | egész évre |
| A szolgáltatók PDF-jeiből készült [közös gyűjtemény](docs/naptar-hozzaadasa.md) | 165 település, ebből 21 élőben is | egész évre |

**VERTIKAL:** Csomád, Csörög, Erdőkertes, Gödöllő, Keszeg, Kisnémedi, Kosd, Őrbottyán, Penc, Rád, Szada, Sződ, Sződliget,
Törökbálint, Vác, Vácduka, Vácegres, Váchartyán, Vácrátót és Veresegyház.

**Budaörs:** a MOHU Budapest oldala utcánként adja meg a napokat, ezért itt az utcát is ki kell választani.

**Szelektív Nonprofit Kft.:** azokon a településeken, ahol az egész településre ugyanaz a naptár érvényes. A napokat a
szolgáltató PDF-jéből olvassa ki, a vegyes hulladékét a megadott hétköznapból számolja. Az ünnepek miatt áthelyezett
vegyeshulladék-szállításokról nem tud, ha a naptárban nincsenek benne. Ha egy település naptárát nem érti biztosan, a közös
gyűjtemény fájlját használja (például Aszódon és Turán); ahol az sincs, azt nem veszi fel (például Hatvan, Heves, Jászberény).

<details>
<summary><b>A Szelektív Nonprofit Kft. további 55 települése</b> (2027. január 1-jén)</summary>

Alattyán, Apc, Átány, Bér, Boconád, Boldog, Buják, Csány, Csécse, Ecséd, Egyházasdengeleg, Erdőkürt, Erdőtarcsa, Erdőtelek,
Erk, Héhalom, Heréd, Hevesvezekény, Hort, Jászágó, Jászalsószentgyörgy, Jászboldogháza, Jászdózsa, Jászfényszaru, Jászivány,
Jászjákóhalma, Jászszentandrás, Jásztelek, Kál, Kálló, Kerekharaszt, Kisbágyon, Kömlő, Nagykökényes, Nagyréde, Nagyút,
Palotás, Pély, Petőfibánya, Pusztamonostor, Rózsaszentmárton, Szarvasgede, Szirák, Szűcsi, Tarnabod, Tarnaörs,
Tarnaszentmiklós, Tarnazsadány, Tenk, Tiszanána, Vámosgyörk, Vanyarc, Visznek, Zagyvaszántó, Zaránk.

A választólistában a szolgáltató összes települése látszik. Ha a tiédnek még nincs fent a naptára, a beállítás ezt kiírja.

</details>

<details>
<summary><b>A közös gyűjtemény 165 települése</b></summary>

Abony, Acsa, Albertirsa, Alsónémedi, Apaj, Áporka, Aszód, Bag, Bénye, Bernecebaráti, Biatorbágy, Budajenő, Budakalász,
Budakeszi, Bugyi, Cegléd, Ceglédbercel, Csemő, Csévharaszt, Csobánka, Csömör, Csővár, Dabas, Dánszentmiklós, Dány,
Délegyháza, Diósd, Domony, Dömsöd, Dunabogdány, Dunaharaszti, Dunavarsány, Ecser, Érd, Farmos, Felsőpakony, Fót,
Galgagyörk, Galgahévíz, Galgamácsa, Gomba, Gyál, Gyömrő, Halásztelek, Herceghalom, Hernád, Hévízgyörk, Iklad, Inárcs,
Ipolydamásd, Ipolytölgyes, Isaszeg, Jászkarajenő, Kakucs, Kartal, Káva, Kemence, Kerepes, Kiskunlacháza, Kismaros,
Kisoroszi, Kistarcsa, Kocsér, Kóka, Kőröstetétlen, Kóspallag, Leányfalu, Letkés, Lórév, Maglód, Majosháza, Makád,
Márianosztra, Mende, Mikebuda, Mogyoród, Monor, Monorierdő, Nagybörzsöny, Nagykáta, Nagykőrös, Nagykovácsi, Nagymaros,
Nagytarcsa, Nyáregyháza, Nyársapát, Ócsa, Örkény, Pánd, Páty, Pécel, Perbál, Perőcsény, Péteri, Pilis, Pilisborosjenő,
Piliscsaba, Pilisjászfalu, Pilisszántó, Pilisszentiván, Pilisszentkereszt, Pilisszentlászló, Pilisvörösvár,
Pócsmegyer, Pomáz, Püspökhatvan, Püspökszilágy, Pusztavacs, Pusztazámor, Ráckeve, Remeteszőlős, Solymár, Sóskút,
Sülysáp, Százhalombatta, Szentendre, Szentlőrinckáta, Szentmártonkáta, Szigetbecse, Szigetcsép, Szigethalom,
Szigetmonostor, Szigetszentmárton, Szigetszentmiklós, Szigetújfalu, Szob, Szokolya, Táborfalva, Tahitótfalu, Taksony,
Tápióbicske, Tápiógyörgye, Tápióság, Tápiószecső, Tápiószele, Tápiószentmárton, Tápiószőlős, Tárnok, Tatárszentgyörgy,
Telki, Tésa, Tinnye, Tóalmás, Tök, Tököl, Törtel, Tura, Újhartyán, Újlengyel, Újszilvás, Üllő, Úri, Üröm,
Váckisújfalu, Vácszentlászló, Valkó, Vámosmikola, Vasad, Vecsés, Verőce, Verseg, Visegrád, Zebegény, Zsámbék, Zsámbok.

</details>

A gyűjteménybe bekerülő javításokat és új évi naptárakat az integráció magától letölti; új kiadás csak új településhez kell.

**Budapesten laksz?** Ez az integráció a fővárost nem ismeri. Oda az
[FKF Budapest Garbage Collection](https://github.com/amaximus/fkf-garbage-collection) való: cím alapján mutatja a szállítási
napokat, és Budaörsön is használható. Független projekt, a hibáit ott jelezd.

**Amire figyelj:**

- **Göd és Dunakeszi** még hiányzik.
- **Érdnél** nincsenek szelektív napok, mert a szolgáltató csak címkeresős térképen adja meg őket.
- Ahol a naptár nem írja le utcánként a napokat (például Solymáron, Diósdon vagy Dabason), ott a beállítás a napot kérdezi.

**Nincs köztük a tiéd?** [Add hozzá](docs/naptar-hozzaadasa.md): elég hozzá a szolgáltató PDF-je vagy szöveges naptára.

## Telepítés

Home Assistant 2026.3 vagy újabb kell hozzá.

1. HACS → ⋮ → *Egyéni tárolók* → add hozzá ennek a repónak a címét *Integráció* típussal, majd töltsd le. Újabb Home
   Assistantban a HACS helyén a beépített *Marketplace* van: ott ugyanígy működik, de egyéni tárolóhoz előbb a GitHubot
   is csatlakoztatni kell.
2. Indítsd újra a Home Assistantot.
3. *Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → Hulladéknaptár.* Válaszd ki a települést (ahol
   utcánként más a rend, az utcát is), majd az emlékeztetőket. Ha az utca nem dönti el, melyik körzet a tiéd, azt is
   megkérdezi.
4. Frissítsd az oldalt, és add hozzá az irányítópulthoz a *Hulladéknaptár* kártyát.

Több helyet is felvehetsz. Az emlékeztetők később az integráció *Beállítás* gombjával, az *Emlékeztetők* pontban módosíthatók.

## Mit ad?

- **Szenzorok:** a következő szállítás, az egyes fajták következő napja, élő forrásnál az utolsó szinkron
  ideje.
- **Naptár** a szállítási napokkal.
- **Emlékeztetők:** előző este (19:00), és ha bekapcsolod, a szállítás reggelén is, a kiválasztott eszközökre. Eszköz nélkül a Home
  Assistantban jelenik meg az értesítés.
- **Várható számla**, ha feltöltöttél legalább egy számlát: [lásd lent](#számlák).
- **Kártya**, külön telepítés nélkül. Yamlben:

```yaml
type: custom:hulladeknaptar-card
entity: sensor.hulladek_erdokertes_kovetkezo_szallitas
show_picture: true # kép
show_list: true # fajtánkénti napok
show_bill: true # várható számla (csak ha van feltöltött számla)
picture_mode: auto # auto (a témához igazodik) | sun (napállás szerint) | day | night
```

## Számlák

A számlák feltöltése nem kötelező: nélküle minden más ugyanúgy működik.

### Feltöltés

Adminisztrátori jogú Home Assistant-felhasználó kell hozzá.

1. Töltsd le a hulladékszállítási számládat **eredeti PDF-ben** (például a Díjnetről). Fotó vagy szkennelt kép nem jó.
2. *Beállítások → Eszközök és szolgáltatások → Hulladéknaptár*, majd a helyednél a *Beállítás* gomb → **Számla feltöltése**.
3. Válaszd ki a PDF-et, és nyomd meg a *Küldés* gombot.
4. Ellenőrizd, amit kiolvasott: időszak, ürítések száma, összeg, határidő. A *Küldés* gombbal mented el; ha bezárod az
   ablakot, nem ment semmit.
5. Ha van még számlád, válaszd a **Még egy számla feltöltése** pontot, különben a **Kész**-t.

Egy számla is elég, a sorrend mindegy. Ha egy időszakhoz újra feltöltesz számlát, az lép a régi helyére.

**Mikor töltsd fel a következőt?** Amikor megjön, negyedévente. Az új egységárat csak az új számlából tudja meg. Érdemes a
januárit is feltölteni: ha benne van az éves hulladéknaptár, abból megjegyzi, melyik nap viszik a vegyes hulladékot, és ezt
használja, ha annak az évnek a naptára már nem tölthető le.

**Törlés:** *Beállítás → Számlák törlése*. Az utolsó számla törlésével a szenzor is megszűnik.

### Mit mutat?

A várható összeg: a negyedév vegyeshulladék-szállításai × az utolsó számla egységára + áfa, egész forintra kerekítve.

A **Várható számla** szenzor értéke a folyó negyedév várható összege. Attribútumai saját kártyához vagy automatizáláshoz:

| Attribútum | Jelentése |
|---|---|
| `period` | A folyó negyedév: `from`, `to`, `count` (összes ürítés), `done` (eddigi ürítések, a mai nélkül), `expected` (Ft) |
| `waiting` | A lezárult negyedévek, amelyekhez még nincs számla (legfeljebb az utolsó négy) |
| `last_bill` | Az utolsó számla: időszak, `count`, `calendar_count`, `gross`, `payable`, `due`, `savings` (rezsimegtakarítás) |
| `bills` | Az utolsó nyolc számla |
| `litres`, `unit_price` | A kuka mérete és a nettó egységár az utolsó számlán |
| `previous_unit_price` | Az előző egységár, ha az utolsó számlán megváltozott |

A kártyán ugyanez látható: a várható összeg, az eddigi ürítések és a számlára váró negyedévek. Ha az utolsó számlán más az
ürítések száma (`count`), mint a naptárban (`calendar_count`), azt is kiírja.

Amit nem tud: hogy a kukát valóban kiürítették-e, és hogy a számlát befizetted-e.

### Adatvédelem

A számlát a saját Home Assistantod olvassa ki, nem küldi el sehova, és a PDF-et utána törli. Csak az időszakot, a dátumokat, a
kuka méretét, az ürítések számát, az összegeket és az éves naptár vegyes hulladékos napját menti. Nevet, címet, számlaszámot és
ügyfélazonosítót nem.

### Ha nem fogadja el a számlát

Amit nem ért biztosan, azt nem menti el.

| Üzenet | Mit tehetsz? |
|---|---|
| *nem olvasható PDF* | Töltsd le újra a számlát; lehet, hogy sérült vagy jelszavas a fájl |
| *nem MOHU hulladékszállítási számla, vagy szkennelt kép* | Az eredeti PDF kell, nem fotó vagy szkennelt példány |
| *másik településre szól* | Annál a helynél töltsd fel, amelyikhez a számla tartozik |
| *olyan tétel van, amit még nem ismerek* | Egyelőre egy kukát és heti egy ürítést ismer, más díj nélkül |
| *az elrendezését nem ismerem*, *az összegei nem jönnek ki* | Nyiss egy [hibajegyet](../../issues), de a számlát ne csatold: személyes adat van rajta |

A felismerés erdőkertesi, 120 literes kukáról szóló számlákkal készült. Ha a *Várható számla* értéke „ismeretlen”, a folyó
negyedévhez nincs naptár. Budaörsnél ez a megszokott, mert öt hétből nem számolható ki egy negyedév: ott csak akkor van
összeg, ha a feltöltött számlában benne volt az adott évi hulladéknaptár.

## Frissítés és adatvédelem

**Közös gyűjtemény:** az idei naptár az integrációval együtt érkezik, ezért internet nélkül is működik. Az integráció 12 óránként
megnézi a [GitHubon](https://github.com/namenyi/ha-hulladeknaptar), van-e a településedhez újabb fájl, decembertől a következő
évit is. Ehhez a település nevét küldi el, az utcát nem. Ha két héten belül elfogynak az ismert napok, és még nincs meg az új
naptár, javítási értesítést kapsz.

**VERTIKAL:** az integráció a teljes naptárfájlt elmenti a Home Assistantban. 12 óránként megkérdezi a szervert, változott-e,
és csak akkor tölti le újra. A következő évi fájlt decembertől keresi. Sem a települést, sem az utcát nem küldi el.

**Szelektív Nonprofit Kft.:** az integráció 12 óránként megnézi a településed oldalát a szolgáltatónál, és akkor tölti le újra a
PDF-et, ha új címre került, vagy ha a mentett egy hétnél régebbi. A következő évit decembertől keresi.

**Budaörs:** az integráció 12 óránként a saját utcád napjait kérdezi le a
[MOHU Budapest oldaláról](https://mohubudapest.hu/hulladeknaptar-budaors), vagyis az utca nevét elküldi neki. A már ismert
napokat elmenti, de ezek kiesés esetén legfeljebb öt hétre elegendők.

Ha az élő források valamelyike nem érhető el, az integráció a mentett napokkal megy tovább, óránként újra próbálkozik, a
kártya pedig kiírja, mikor volt az utolsó sikeres szinkron.

## Jó tudni

Nem hivatalos projekt, nincs kapcsolatban a VERTIKAL Grouppal, a Szelektív Nonprofit Kft.-vel vagy a MOHU-val. A naptár a
szolgáltatóké; eltérés esetén az ő naptáruk a mérvadó ([VERTIKAL](https://ugyfelszolgalat-vertikalgroup.hu/hulladeknaptar),
[Szelektív Nonprofit Kft.](https://szelektivkft.hu/telepulesek), [MOHU Budapest](https://www.mohubudapest.hu)).

A kód és a képek [MIT licenc](LICENSE) alatt használhatók; ez a naptár adataira nem vonatkozik. A képen látható SULO a
gyártó védjegye; a projektnek a céghez sincs köze.

## Development

```bash
uv venv --python 3.14 && uv pip install -r requirements-test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest
```

If the tests stop with an error about `habluetooth`, install the version in Home Assistant's `package_constraints.txt`, as
[the workflow](.github/workflows/check.yml) does.

The calendar files are checked with `python tools/calendars/convert.py check`; see [the guide](docs/naptar-hozzaadasa.md). In December and January
[a workflow](.github/workflows/calendars.yml) collects the new ones in a pull request.

The pictures are rendered with Blender: see the head of [`truck.py`](tools/pictures/truck.py).
