# Település hozzáadása

Egy település egy évi naptára egy szöveges fájl: `custom_components/hulladeknaptar/calendars/<év>/<település>.yaml`
(a fájlnév kisbetűs és ékezet nélküli, például `2027/pecel.yaml`). Ha a szolgáltató csak PDF-et vagy táblázatot ad ki, ezzel
kerülhet be a település az integrációba.

## Lépések

1. Szerezd be a szolgáltató hivatalos naptárát.
2. Készítsd el a fájlt:
   - **A DTkH PDF-je** ([települések](https://www.dtkh.hu/telepules)) esetén:
     `python tools/calendars/convert.py convert naptar.pdf --source https://www.dtkh.hu/…`
   - **A MOHU Budapest PDF-jei** településenként eltérnek: a `convert` a pécelihez hasonlót érti, a többinél szól.
   - **Más elrendezésnél:** `python tools/calendars/convert.py prompt naptar.pdf` (vagy `.txt`) kiír egy promptot. Add be egy
     nyelvi modellnek (Claude, ChatGPT stb.), a válaszát mentsd el a helyére.
   - Vagy írd meg kézzel, az alábbi formátumban.
3. Ellenőrizd: `python tools/calendars/convert.py check`. A `✗` hiba, a `?` gyanús eltérés: a két beosztásban másképp
   írt utcanév, vagy a többi közé nem illő nap (`irregular`), ami lehet elírás is.
4. **Nézd végig szemmel is** az eredeti mellett: a dátumokat mind, az utcákból legalább a határeseteket.
5. A fájl elejére írd megjegyzésbe a forrás címét, és azt is, amit kézzel javítottál vagy kihagytál.
6. Küldj pull requestet, és linkeld be a hivatalos naptárt. Beolvasztás után a települést már használók új kiadás nélkül, fél
   napon belül megkapják a fájlt (`CALENDAR_URL` a [`const.py`](../custom_components/hulladeknaptar/const.py)-ban), ezért csak
   ellenőrzött naptár kerüljön a `main` ágra.

A scripthez Python 3.13 vagy újabb kell, és `pip install pyyaml pypdf pdfplumber`.

## Formátum

A legegyszerűbb eset: az egész településen ugyanaz a rend.

```yaml
town: Mintafalva
year: 2027
provider: Minta Kft. # aki a naptárt kiadja; ez látszik forrásként
page: https://example.com/hulladeknaptar
out_by: "4:00" # csak ha nem reggel 5:00-ig kell kitenni a kukát; idézőjelben
collections:
  vegyes:
    weekly: kedd
  papir:
    dates:
      1: [7]
      2: [4]
  muanyag:
    dates:
      1: [21]
      2: [18]
```

### Szállítási napok

| Kulcs | Jelentése |
|---|---|
| `weekly` | Minden héten ezen a napon: `hétfő`, `kedd`, `szerda`, `csütörtök`, `péntek`, `szombat`, `vasárnap` |
| `dates` | Felsorolt napok hónaponként: `1: [7, 21]` = január 7. és 21. A `weekly` mellett pótnapokra jó |
| `except` | Kimaradó napok, ugyanígy írva. Csak olyan nap lehet, amelyik egyébként szállítási nap lenne |

A hónapot nulla nélkül írd (`8:`, nem `08:`).

### Hulladékfajták

`vegyes`, `szelektiv` (egy kukába gyűjtött papír, műanyag, fém), `papir`, `muanyag`, `uveg`, `zold`, `fenyo`.

Csak azt írd be, amit külön visznek. Ha a zöldhulladék januárban és februárban csak fenyőfát jelent, az akkori napok a `fenyo`
alá kerüljenek.

### Körzetek

Ha nem mindenhol ugyanakkor viszik, a település beosztásokból (`zonings`), azok pedig körzetekből (`districts`) állnak:

```yaml
town: Mintaváros
year: 2027
provider: Minta Kft.
page: https://example.com/hulladeknaptar
collections: # ami az egész településen közös; elhagyható
  fenyo:
    dates:
      1: [8]
zonings:
  - name: Vegyes hulladék
    districts:
      - name: I. körzet (szerda)
        collections:
          vegyes:
            weekly: szerda
        streets:
          - Fő utca
          - Hosszú utca (1–50. szám)
      - name: II. körzet (csütörtök)
        collections:
          vegyes:
            weekly: csütörtök
        streets:
          - Hosszú utca (51. számtól)
          - Tó utca
  - name: Szelektív hulladék
    districts:
      - name: Északi rész
        collections:
          szelektiv:
            dates:
              1: [7, 21]
      - name: Déli rész
        collections:
          szelektiv:
            dates:
              1: [14, 28]
```

- **Külön beosztás** kell, ha a körzethatárok fajtánként máshol húzódnak. Ha együtt mozognak, elég egy, több fajtával.
- Egy fajta csak egy beosztásban szerepelhet, és minden körzetnév legyen más.
- A körzet nevébe írd bele a napot is: abból ismer rá mindenki a sajátjára.
- A `streets` elhagyható; ilyenkor a felhasználó a körzetet választja ki.
- **Az utca szakasza zárójelbe kerül** az utcanév után.

A beállítás csak akkor dönt az utca alapján, ha az utca egyetlen körzetben szerepel, szakasz nélkül. Minden más esetben
rákérdez. Ha tehát a hivatalos naptár nem egyértelmű, hagyd úgy a fájlban is, ne találgass.

## Új év

Az új naptár új fájl az új év mappájában; a tavalyi maradhat. Lehetőleg ne változtass a körzetek és az utcák nevén: akinél a
beállításkor kérdezni kellett a körzetet, annak a neve alapján találja meg az integráció az újban.

## Új hulladékfajta

A `const.py` `KINDS` listája mellett kell hozzá szöveg a `reminder.py`-ban, név a két fordításban, ikon az `icons.json`-ban, és
szín a kártyán. A tesztek szólnak, ha valamelyik kimaradt.

## Új online forrás

Ha egy szolgáltatónak letölthető, géppel olvasható naptára van, jobb azt bekötni: a [`providers.py`](../custom_components/hulladeknaptar/providers.py)
írja le, mit kell tudnia egy forrásnak, a [`source.py`](../custom_components/hulladeknaptar/source.py) (VERTIKAL) a minta.
Ha csak a következő hetek és csak utcánként kérdezhetők le, a [`mohu.py`](../custom_components/hulladeknaptar/mohu.py) (Budaörs).

## Az új évi naptárak begyűjtése

Decemberben és januárban a [`calendars.yml`](../.github/workflows/calendars.yml) naponta végignézi azokat a településeket,
amelyeknek tavalyról van fájljuk, de az új évre még nincs (kézzel: `python tools/calendars/collect.py`). Amit talál, egyetlen
pull requestbe gyűjti:

- **Elkészült:** a `convert.py` értette a naptárt, és a körzetek ugyanazok, mint tavaly. Ezeket is át kell nézni.
- **Kézzel kell elkészíteni:** a link megvan, de az elrendezést a program nem ismeri, vagy változtak a körzetek. A kész fájlt
  ugyanarra az ágra tedd; a következő futás nem írja felül.
- **Még nem találtam:** a cím is megváltozhatott, ezért december végén érdemes ezeket kézzel megkeresni.

A címet a tavalyi fájl `# Forrás:` sorából találja ki, ezért oda a PDF teljes címe kerüljön. A repóban engedélyezni kell: *Settings
→ Actions → General → Allow GitHub Actions to create and approve pull requests*. Ha a linken kívül még nincs egyetlen elkészült
fájl sem, nem nyílik pull request, a lista a futás összefoglalójában látszik.
