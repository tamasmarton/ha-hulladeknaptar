# Terv: több település, több forrás

## Cél

- A VERTIKAL-integráció változatlanul működik, a meglévő beállításokkal együtt.
- Mellette bárki hozzáadhat egy települést egy szöveges naptárfájllal, pull requestben. Az első: Pécel, 2027.
- Később más online forrás is beköthető a felület átírása nélkül.
- A számlaolvasóhoz nem nyúlunk.

## Amit a péceli PDF megmutatott

1. **Két, egymástól független körzetbeosztás van.** A vegyes hulladéké (I. / II.) és a szelektívé meg a zöldhulladéké (1. / 2.)
   nem ugyanott húzódik, így négy kombináció létezik. Egyetlen „körzet” mező nem elég.
2. **Az utca nem mindig dönt.** Van utca, amelynek szakaszai más körzetbe esnek (József Attila utca), és van, amelyik szakasz
   nélkül szerepel mindkettőben (Hősök útja). Ilyenkor kérdezni kell, nem találgatni.
3. **A januári és a februári zöldhulladék valójában fenyőfa.**
4. A vegyes hetente ugyanazon a napon megy, a többi felsorolt napokon.
5. Az utcanevek a PDF két felében helyenként eltérnek (elírások), ezeket kézzel kell egyeztetni.

## Felépítés

| Fájl | Szerepe |
|---|---|
| `schedule.py` | Közös fogalmak: hely, napok, `YearCalendar` felület. A VERTIKAL fájlformátuma (`YearFile`) itt marad |
| `source.py` | A VERTIKAL-forrás, mint eddig |
| `calendar_file.py` | **új** – a települési naptárfájl formátuma és szigorú ellenőrzése, Home Assistant nélkül is használható |
| `local.py` | **új** – a repóban lévő naptárfájlok mint forrás |
| `providers.py` | **új** – a források felülete és listája; új online forrást itt kell bejegyezni |
| `calendars/<év>/<település>.yaml` | **új** – a naptárak |
| `tools/calendars/convert.py` | **új** – PDF-ből vagy szövegből naptárfájl, és ellenőrzés |

**Egy forrás tudja:** a településeit, egy hely éves naptárait, elérhető-e, és ki adja az adatot.
**Egy éves naptár tudja:** az utcákat, hogy egy adott utcánál milyen kérdés maradt nyitva, és egy hely napjait.

### Naptárfájl

YAML, mert kézzel is írható, és lehet benne megjegyzés. Egy fájl = egy település egy éve. A beosztás (`zonings`) körzetekből áll,
a körzet szállítási napokból és utcákból. Egy hulladékfajta csak egy beosztásban szerepelhet.

### Beállítás

Település → utca (kihagyható, ha nincs a listában) → annyi körzetkérdés, ahány beosztást az utca nem dönt el. Azt, amit az utca
eldönt, nem mentjük el, így a jövő évi naptár magától érvényes lesz.

### Hulladékfajták

Zárt lista marad, kibővítve: vegyes, szelektív, papír, műanyag, üveg, zöldhulladék, fenyőfa. Szenzor csak ahhoz készül, ami az
adott helyen van. A zárt lista miatt van mindegyiknek fordítása, színe és ikonja; teszt őrzi, hogy egyik helyről se maradjon ki.

### Átalakító script

A MOHU Budapest PDF-elrendezését szabályokkal olvassa, és visszautasítja, amit nem ért. Minden dátumot összevet a hét napjával.
Más elrendezéshez kész promptot ad, amelyet bármelyik nyelvi modellnek be lehet adni; az eredményt ugyanaz az ellenőrző fogadja.
API-kulcs és szolgáltatófüggőség így nem kerül a repóba.

## Döntések és korlátok

- **A naptár az integrációval együtt frissül.** Az új év fájlja új kiadással érkezik (HACS). Ha egy hely napjai két héten belül
  elfogynak, javítási értesítés szól.
- Ha egy település a VERTIKAL-nál és fájlként is megvan, az élő forrás nyer.
- A reggel 5:00-s határidő egyelőre közös, Pécelen is ennyi.
- Külön papír, műanyag és üveg kuka képe még nincs; a kártya ezekhez a sárga kukát mutatja.

## Lépések

1. Naptárfájl-formátum és ellenőrzés, tesztekkel.
2. Átalakító script; a péceli naptár elkészítése és egyeztetése a PDF-fel.
3. Források felülete, helyi forrás, hulladékfajták, szenzorok, kártya.
4. Beállítási folyamat és fordítások.
5. Code review, javítások.
6. Kipróbálás valódi Home Assistantban.
7. Leírás felhasználóknak és közreműködőknek.
