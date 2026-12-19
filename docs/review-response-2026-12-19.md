# Svör við rýni 19. desember 2026

Rýnin var gerð á main `789e5c7` og v4 `cac4fac`. Breytingarnar eru á main og v4 og í opna safninu
(github.com/olisig22/landnam-world). Próf keyra í GitHub Actions við hverja breytingu (`tests/`).

## A: fyrir opnun

| Atriði | Staða | Hvar / próf |
|---|---|---|
| A1.1 Opnun eftir staðfestri stöðu | Lagað. Klukka gestsins opnar ekkert. Við núll spyr síðan `/api/status`. Inngangur sést aðeins ef `site/opening.json` segir `open` (sett eftir hlið 28. des.) og heimurinn með því nafni tekur umferðir (púls í featured.json, nýrri en 1 klst.). Annars „bíður staðfestingar“ eða „frestað“ með skýringu. | `src/worker.js` status(), `featured.py` pulse, `site/index.html` opened(); próf í `tests/worker.test.mjs` |
| A1.2 Gömul gögn á lifandi korti | Lagað. Aldur state.json mældur með klukku þjónsins (Date-haus), ekki tímum í skránni. Sambandsleysi sagt eftir 3 misheppnaðar sóknir, síðustu gögn sýnd með tíma. | `web/index.html` poll(), renderNow() |
| A2.1 Póstskráning | Lagað. Misheppnuð sending gefur 502 og síðan segir það. Staðfestingartengill sem nær ekki að vista: `subscribed=2`, „sami tengill virkar síðar“. | `src/worker.js`; próf |
| A2.2 Atkvæði vistað áður en þjónn svarar | Lagað. Val vistast aðeins eftir `ok` frá þjóni. Við villu stendur fyrra val og villutexti. | `site/index.html` cast() |
| A2.3 Talning á sama lykli | Lagað. Atkvæði skrifar aðeins eigin lykil. Samtala endurtalin mest á 5 mín. fresti og endanlega eftir daginn. Jafntefli sýnt sem jafntefli. Texti segir „eitt atkvæði á tengingu“. | `src/moments.js`; próf |
| A3 Analytics fyrir samþykki | Lagað. Google-skriftan er ekki sótt fyrr en gestur samþykkir. | `site/consent.js` |
| A4.1 Villa í miðri umferð | Lagað. Opnum færslum er hent og heimurinn hlaðinn aftur frá síðustu heilu umferð. Röð vera og reita er nú föst, svo endurhlaðinn heimur dregur sömu tilviljanir. Próf: villa eftir 5. aðgerð í umferð 61 eða 121, svo áfram. Skráin er nákvæmlega eins og í heimi sem aldrei brotnaði, bæði á 3.5 og 4.0, og engar tvöfaldar ákvarðanir. | `run.py`, `landnam/engine.py`; `tests/test_engine.py` |
| A4.2 Fryst uppfærsla án marketing | Lagað. Hver slóð sótt sér, slóð sem vantar stöðvar ekki hinar. | `deploy/supervisor.sh` |

## B: upplifun og rekstur

| Atriði | Staða |
|---|---|
| B1 Skráning og fyrsta saga ofar | Tenglar undir klukkunni: í deilu Orul og Elel og í skráningu. „(soon)“ farið úr fæti. Fyrsta skjá ekki breytt að öðru leyti. |
| B2 Heimur við hvert atvik | Kortið segir nú hvaða heim það sýnir og frá hvaða degi (líka fyrir skjálesara). Varanleg slóð fyrir hverja sögu með eigin forskoðun: **ógert**, fyrir opnun. |
| B3 Lyklaborð | Níu verur ná Tab, örvar fara á milli, afrit hliðanna falin skjálesurum. |
| B4 Ár við umferð 120 | Lagað alls staðar (moments, featured, X, Discord, kort). Próf. |
| B5 Síðasta bréfið | Áskrift að veru sem dó er fjarlægð aðeins eftir að bréfið fór. Ef ekkert fór: 502 og sent aftur næst. |
| B6 Sjálfvirk próf | `.github/workflows/test.yml`: hrun og endurhleðsla (3.5 og 4.0), ár, Worker (staða, atkvæði, jafntefli, skráning), setningafræði. Útgáfumerki: sett eftir lokaæfingu. |
| B7 Tengja kóðann | Forsíða og fótur vísa á opna safnið og SETTINGS.md, kostnaður nefndur. LessWrong-drögin eru hjá höfundi, hann leiðréttir tengilinn. sitemap lastmod uppfært. |
| B8 Kostnaður umferða sem ljúka ekki | Lagað. Talinn í dagsþaki í öllum tilvikum. Afrit byrjar með eigið þak. |
| B9 Varðveisla frumgagna | Lagað. Svör eldri en 6.000 umferða fara í `archive/decisions-<frá>-<til>.jsonl.gz` áður en þeim er eytt úr gagnagrunni. Prófað. |
| Hver valdi aðgerðina | `decisions.planned`: 0 nýtt svar, 1 eigin áætlun eða venja, 2 afleysing heimsins. |
| Gagnaflutningur | Lifandi síðan sækir á 15 sek. fresti (ekki 2,5), ekkert á meðan flipinn er falinn. |

## C: Labs og gögn

| Atriði | Staða |
|---|---|
| C1 „Memories emptied“ | Heitir nú „Life history reset“ / „personal history reset“, og það sem lifir er nefnt (verkkunnátta, ættir, umhverfi, loforð í sameiginlegri skrá). Hvort opin loforð eigi að sjást eftir endurstillingu verður ákveðið í forskráningu Ship of Theseus. |
| C2 Allar greinar úr sama ástandi | Lagað. Greinar sem nefna sama `uppruni@umferð` byrja úr einni skyndimynd, tekinni einu sinni. |
| C3 Sami hraði | Regla skráð í LABS.md: greinar sömu rannsóknar á sama hraða og fjárheimild. Fork-a (60 s / $6) víkur frá móður (720 s / $10). Það er tekið fram í niðurstöðu 20. des. |
| C4 Nefnari í prófunarpökkum | `tools/reviewpack.py` telur nú ákvarðanir, ný svör og áætlun/venju sér. |
| C5 Auðkenni meðferðar | Ógert: prompt_hash auðkennir aðeins sameiginlegan reglutexta. Stillingar hverrar keyrslu eru í meta `config`. Sér auðkenni fyrir einstaklingsbundna mótun kemur fyrir fyrstu Labs-rannsókn. |
| C6 „Raid“ | Lagað á 4.0 17. des.: taka af stað sem annar reisti er skráð hlutlaust og vitni dæma sjálf. 3.5 (prófunarheimur 3) er óbreyttur, frystur. |

## Ekki enn gert

- Varanleg slóð og forskoðun fyrir hverja sögu (B2).
- Endurheimt úr afriti á hreinum grunni og rof á einu líkani. Æft 28.–30. des. eins og rýnin leggur til.
- Útgáfumerki í Git eftir lokaæfingu.
- Auðkenni fyrir einstaklingsbundna mótun (C5).
- Mörk Workers KV á ókeypis áskrift (1.000 ritanir og 1.000 list á dag). Ef umferð verður mikil þarf greidda áskrift.
