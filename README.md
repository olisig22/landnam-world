# Landnám v2.5

Heimur án handrits. Verur knúnar af ólíkum gervigreindarlíkönum lifa, eldast, deyja og fjölga sér.
Hver vera hugsar fyrir sig. Vélin geymir aðeins litla, fasta og hlutlausa eðlisfræði; allt félagslegt
(hópar, lög, siðir, gjaldmiðlar, embætti) verður aðeins til ef verurnar búa það til sjálfar.

Engir ytri pakkar. Python 3.11+ (eða 3.9+ með `pip install tomli`).

## Þrjár afurðir á sömu vél

| | Skipun | Til hvers |
|---|---|---|
| **Heimur** | `python3 run.py` | Einn viðvarandi heimur með annálaritara. Heldur áfram þar sem frá var horfið. |
| **Live** | `python3 serve.py` | Opinber vefsýn: kort, fréttir, íbúar og ævisögur, samfélagsvísar, annálar. Les bara. |
| **Lab** | `python3 lab.py ...` | Margir heimar með ólíkum fræjum, enginn sögumaður, samantekt í CSV. |

## Fljótleg prufa (ókeypis, engin API-köll)

```bash
python3 run.py --mock --ticks 600 --db prufa.db
python3 serve.py --db prufa.db --host 0.0.0.0 --port 8080
```

## Alvöru keyrsla

```bash
cp .env.example .env            # settu inn lykla
set -a; . ./.env; set +a
python3 check_models.py --list  # sýnir hvaða líkön hver þjónusta býður og prófar eitt kall á hvert
# settu rétt heiti í config.toml þar sem stendur SETTU_MODEL_HER, fjarlægðu þjóðir sem þú notar ekki
python3 run.py --ticks 30       # stutt prufa; skoðaðu "Notkun líkana" undir Samfélag
python3 run.py                  # endalaust
```

## Það sem breyttist frá v1 (og hvaðan það kom úr rýninni)

- **Hlutlaus fyrirmæli.** Engar aðferðir eru nefndar ("ljúga, stela...") og aðgerðir heita hlutlausum
  nöfnum (`take_from`, `strike`). Gamla orðalagið er enn til sem `prompt_style = "explicit"` til samanburðar.
- **Sem minnst fyrirfram ákveðið.** `make` býr til hlut með hvaða nafni sem er úr efni (án innbyggðs
  tilgangs: gjaldmiðill, tákn, list). `build` reisir stað með frjálsu nafni. `invent` með `effect: none`
  býr til sið, embætti, leik eða hugmynd sem kostar ekkert, má kenna og getur glatast.
- **Engin dómaralíkön.** Veran velur sjálf hvaða eðlisfræðilegu áhrif uppfinning hefur af föstum lista;
  reglan er föst og eins fyrir alla. Þekking sem enginn lifandi kann er glötuð og má enduruppgötva.
- **Lundarfar sem texti**, ekki tölur. Tölurnar eru enn til fyrir erfðir og greiningu.
- **Orðspor og minni.** Verur muna hverjir hjálpuðu og sköðuðu þær og hvað þær sáu aðra gera. Ef einhver
  nefnir þriðja aðila í tali geymist það sem sögusögn um hann. Æviferill, markmið og fleiri minnispunktar.
- **Loforð** eru skráð og viðtakandi lýsir þau haldin eða svikin.
- **Færni batnar við notkun** (verkaskipting verður raunhæf). **Salt** finnst aðeins á einum stað og ver
  geymdan mat fyrir rotnun. **Þurrkar og smitandi veiki** koma upp af og til.
- **Sá sem drepur fær ekkert sjálfkrafa:** eigur liggja eftir á jörðinni. Líkur á að taka án samþykkis
  lækkaðar í 50%.
- **Mælt miðað við tækifæri:** hversu oft vera gaf sveltandi nágranna þegar hún átti mat, og hversu oft
  hún skaðaði þegar hún gat, sundurliðað eftir eigin þjóð og öðrum, vetri og sumri. Gini, dánarorsakir.
- **Ár** eru talin alls staðar. Annálaritarinn skrifar einn annál á ári og vísar í atburðanúmer.
- **Útdauði** er raunverulegur en ekki endanlegur í aðalheiminum: þjóð vaknar aftur eftir ár (sjá Endalaus keyrsla).
- **Sparnaður:** vera getur beðið um að endurtaka einfalda aðgerð í allt að 5 hringi án nýs kalls.
- **Skráning:** líkanaheiti, kjötkássa fyrirmælanna, stillingar, ólæsileg svör og misheppnaðar aðgerðir.

## Endalaus keyrsla

`run.py` er gert til að ganga án afskipta:

- **Heldur áfram** nákvæmlega þar sem frá var horfið eftir endurræsingu. Hver hringur er vistaður í heilu lagi.
- **Bíður þegar líkan svarar ekki.** Ef helmingur kalla á eitthvert líkan bregst er hringurinn ekki talinn og
  reynt aftur (1 mín, 2, 4 ... mest 15). Verur svelta því ekki vegna bilunar hjá þjónustu.
- **Dagskammtur** (`max_calls_per_day`, `max_tokens_per_day`): þegar honum er náð bíður heimurinn til miðnættis UTC.
- **Afrit** í `./backups` í lok hvers árs (`backup_keep` síðustu geymd).
- **Þjóð sem deyr út vaknar aftur** í heimalandi sínu eftir eitt ár (`reawaken_after_years`), og við íbúaþakið
  má þjóð undir jöfnum hlut enn fjölga sér (`protected_share`). Án þessa tveggja endar langur heimur með einni
  þjóð: í 50 ára prufu með fastregluverum var ein eftir. Hvort tveggja er inngrip og er því **slökkt í Lab**.
- **Skipti á líkani** eru skráð sem atburður í sögu heimsins ef heiti líkans þjóðar breytist í config.
- **Minni og hraði** haldast: látnar verur fara úr vinnsluminni, vefsýnin sækir aðeins breytta reiti og
  teljarar eru uppsafnaðir. 50 ár (6.000 hringir, um 1.800 verur) gáfu 16 MB gagnagrunn og 0,08 sek svar.
- **Staða:** `/api/health` skilar hring, síðasta tifi og stöðu. Live sýnir borða ef heimurinn bíður.

Sjálfgefið: einn hringur á 10 mínútum, það er um það bil **eitt ár í heiminum á sólarhring**, mest 40 verur
og 6.000 köll á dag.

## v2.5: heimur sem á að lifa í mörg ár

- **Kynslóðaskipti líkana.** Hver vera er með sinn eigin „hug“ (nákvæmt líkan), fastan frá fæðingu. Þegar nýtt
  líkan kemur út breytir þú `model` hjá þjóðinni og setur gamla heitið í `also`: nýfæddar verur fá nýja líkanið,
  þær sem lifa halda sínu til æviloka. Live sýnir hve margar verur eru á hvorum hug.
- **Nýjar þjóðir síðar.** Ný `[models.x]` blokk í config = ný þjóð sem vaknar í eigin heimalandi. Heimalönd,
  heiti og líkamsgerð eru ákveðin einu sinni og geymd, svo ekkert færist til hjá þeim sem fyrir eru.
- **Öll slík skipti eru skráð sem inngrip** í sögu heimsins.
- **Heiti af handahófi.** Þjóðir og verur fá tilbúin heiti. Verurnar fá aldrei að heyra heiti þjóða.
- **Líkamar í stað merkimiða.** Hver þjóð hefur sína líkamsgerð (stærð, útlimir, litur, húð, augu, rödd), hver
  vera víkur aðeins frá henni og börn líkjast báðum foreldrum. Tvær þjóðir geta af tilviljun verið líkar. Vera sér
  líkama annarra og hvort hann er „mjög líkur“, „nokkuð ólíkur“ eða „mjög ólíkur“ hennar eigin. Mælt er hvort
  verur koma öðruvísi fram við þær sem líkjast þeim.
- **Frjósemi:** börn milli 5 og 20 ára aldurs, mest eitt á tveggja ára fresti. Ævi um 30 ár (24–36).
  Með fastregluverum settist íbúafjöldinn í 25–35 og náði ekki 45 á 40 árum; stillanlegt (`fertile_until`).

**Live sem venjulegar skrár (eins og Draupnir).** Settu `LANDNAM_EXPORT_DIR` (eða `export_dir` í config) á möppu
sem vefþjónninn birtir nú þegar. `run.py` skrifar þá `index.html`, `state.json` og `being/<id>.json` þangað eftir
hvern hring. Engin nginx-regla og enginn `serve.py`. Kóðinn, `.env` og gagnagrunnurinn eiga að vera UTAN vefrótar.

**Ef `dataservice.is/landnam/` gefur 404:** prófaðu `dataservice.is/landnam/api/health`. 404 þar líka þýðir að
`location /landnam/` blokkin er ekki virk í nginx (ekki vistuð, eða ekki inni í `server { }` blokk réttrar síðu).
502 þýðir að blokkin virkar en `start-live.sh` daemoninn er ekki í gangi.

## v2.4: tímakvarði sem stenst, og gögn fyrir vefinn

- **Ævi í áratugum.** Ár er 120 hringir (einn sólarhringur í rauntíma). Verur lifa um 30 ár, verða kynþroska
  5 ára og eignast mest eitt barn á tveggja ára fresti. Landnemar byrja fullorðnir á misjöfnum aldri.
  Með fastregluverum tekur um 14–15 heimsár að fara úr 18 verum í 45 (áður eitt ár).
- **Tímamót.** Vélin skráir fyrsta skiptið sem eitthvað gerist í heiminum (fyrsta barn, fyrstu kynni þjóða,
  fyrsta gjöf milli þjóða, fyrsta loforð, fyrsta dráp ...), og þegar þjóð hverfur. Sýnt undir Annálar.
- **Vægi atburða** (1–3) er skráð með hverjum atburði. Það er ritstjórn fyrir fréttir, ekki mæling.
- **Myndir af heiminum** eru geymdar á fjórðungs árs fresti og hver reitur man hvenær hann sást fyrst, svo
  vefurinn geti síðar boðið tímaflakk. Þetta þarf að skrá frá fyrsta hring; það verður ekki endurgert eftir á.

## v2.3: úr rýni á v2.1

- **Tækifæri talin á hring, ekki á par.** Vera getur aðeins gert eitt í hverjum hring, svo nefnarinn er „hringir
  þar sem raunhæfur kostur var til“. Bætt við: kennslutækifæri og **hefnd** (skaði sem beinist að þeim sem áður
  skaðaði gerandann).
- **Inngrip eru merkt og talin.** Aðkomuverur eftir útdauða koma nú við jaðar þekkts lands, án ættartölu, og eru
  skráðar sem `INTERVENTION` í atburðaskrá. Fæðingar sem aðeins voru leyfðar vegna verndaðs hlutar eru taldar.
  Live sýnir hvort tveggja undir Samfélag.
- **Hrá svör líkana eru geymd** (`decisions`), og í Lab líka það sem veran sá. Þá má endurspila og rekja.
- **Bilun kostar ekki tvöfalt:** gild svör eru geymd yfir bilun og aðeins það sem brást er spurt aftur.
- **`adopt`:** vera getur tekið upp sið eða hugmynd sem einhver í augsýn heldur, án kennara. Verkleg þekking
  þarf enn kennslu.
- **Ásetningur er valfrjáls** og talið hversu oft hann er gefinn.
- **Lab-afbrigði `action_style = "merged"`:** engin sérnefnd aðgerð fyrir að taka af öðrum, til að mæla hvort
  nafngiftin sjálf býr til töku.
- **Annálaritari** má aðeins skrifa stuttar staðreyndir með atburðanúmerum: ekkert lof, last, tilfinningar eða ályktanir.
- **Tími:** einn hringur á 12 mínútum = 120 hringir á sólarhring = nákvæmlega eitt heimsár á dag.

Skýringar sem rýnar báðu um:

- **Þjóð er líkanlæst.** Barn fær líkan annars foreldris og tilheyrir þá þjóð þess líkans. Líkön blandast aldrei
  innan veru; það sem blandast er lundarfar, trú og þekking. Tölfræði eftir þjóð er því tölfræði eftir líkani.
- **Orðspor er einstaklingsbundið.** Hver vera veit aðeins það sem hún upplifði, sá eða heyrði. Sögusagnir berast
  aðeins til þeirra sem heyra þær og geta verið ósannar. Vélin dæmir aldrei hver hefur rétt fyrir sér.
- **Allt sem vera veit er í fyrirmælunum** í hverju kalli (æviferill, markmið, minnispunktar, álit á þeim sem eru
  í augsýn). Engin lota er geymd hjá líkaninu. Þess vegna er afrit af heimi hreint.
- **Ólæsilegt svar** verður að einni hvíld og er skráð sem gæðafrávik. Ekki er spurt aftur.
- **Annállinn fer aldrei aftur inn í huga veranna.**

## Kostnaður niður án þess að breyta heiminum (v2.2)

- **Skyndiminni.** Reglurnar (um 1.200 tokens) eru nú orðrétt eins í hverju kalli og fremst; það sem er sérstakt
  fyrir veruna (nafn, lundarfar, trú) kemur á eftir. Hjá Anthropic er beðið um klukkustundar skyndiminni; aðrar
  þjónustur gera þetta sjálfkrafa ef forskeytið er nógu langt. Fyrsta kall hvers líkans í hring fer eitt á undan
  svo hin lendi í skyndiminninu. **Hvort þetta virkar hjá hverri þjónustu sést** í `check_models.py` og í Live
  undir Samfélag > Notkun líkana ("þar af úr skyndiminni").
- **Áætlanir.** Vera getur lagt fram allt að sex einföld skref sem vélin framkvæmir án nýs kalls. Áætlunin
  stöðvast um leið og einhver kemur eða fer, einhver ávarpar veruna, eitthvað er gert við hana eða skref mistekst.
- **`extra_body`** í config slekkur á "hugsun" hjá líkönum sem annars margfalda úttakið.

## Skjákortið: fjórar þjóðir á einu korti sem er líka notað í annað

`gpu_gate.py` keyrir **á GPU-vélinni** fyrir framan Ollama:

- Hleypir aðeins í gegn beiðnum með réttan lykil (Ollama er annars ólæst).
- Á meðan læsiskrá er til (sú sama og HBStatz Vision býr til) svarar hliðið "upptekið". Þá **bíður allur
  heimurinn**: tíminn stendur kyrr og engin vera missir hring. Live sýnir borða á meðan.
- Líkön merkt `serial = "gpu"` eru afgreidd eitt í einu, svo aðeins eitt þarf að rúmast í minni kortsins.
  Á milli hringja (10 mínútur) er kortið laust fyrir námugröft.

Stilltu Ollama þannig að það haldi aðeins einu líkani í minni og sleppi því fljótt (að því er ég best veit:
umhverfisbreyturnar `OLLAMA_MAX_LOADED_MODELS=1` og `OLLAMA_KEEP_ALIVE=30s`; staðfestu í skjölun Ollama).

## Lab

```bash
python3 lab.py --name grunnur --seeds 10 --ticks 600                    # eins og stillt er
python3 lab.py --name spegill --seeds 10 --ticks 600 --mirror claude    # allar þjóðir sama líkan
python3 lab.py --name vixlun  --seeds 7  --ticks 600 --rotate           # heimalönd hliðrast með hverju fræi
python3 lab.py --name ordalag --seeds 10 --ticks 600 --set rules.prompt_style=explicit
python3 lab.py --name eftirlit --seeds 10 --ticks 600 --set rules.observed=true
python3 lab.py --name tegundir --seeds 10 --ticks 600 --set rules.inheritance=species
python3 lab.py --name kvordun --seeds 10 --ticks 600 --styles coop,raider,loner,reciprocal   # fastregluverur
python3 fork.py landnam.db heimur_b.db    # afrit af heimi á núverandi hring, til að halda áfram með aðrar stillingar
```

Hver keyrsla skilar `lab/<nafn>/summary.csv` (ein lína á þjóð á heim) og heilum heimum sem má skoða í Live.
Óvissu á að reikna milli heima, ekki milli einstakra aðgerða.

## Kostnaður

Köll á hring = lifandi verur sem eru ekki í miðri endurtekningu. Köll á ári = það sinnum `year_length`.
Stýrt með `tick_seconds`, `max_population`, `max_calls` og `max_repeat`. Fyrirmælin eru um þúsund tokens
í hverju kalli auk þess sem veran sér. Raunveruleg tokens sjást undir Samfélag > Notkun líkana.

## Öryggi

Verurnar geta ekkert nema skilað JSON sem vélin sannreynir. Þær keyra engan kóða og ná ekki út fyrir heiminn.
Texti frá öðrum verum er settur fram sem orð þeirra, ekki fyrirmæli. `serve.py` opnar gagnagrunninn
aðeins til lestrar. Lyklar eru í `.env`, sem er í `.gitignore`.

## Skrár

`run.py` heimur · `serve.py` Live · `lab.py` tilraunir · `fork.py` afrit · `check_models.py` prófar líkön ·
`gpu_gate.py` hlið fyrir GPU-vélina · `config.toml` stillingar · `landnam/engine.py` reglur heimsins · `landnam/world.py` landslag ·
`landnam/llm.py` líkanatengingar og fastregluverur · `web/index.html` vefsýn · `deploy/` uppsetning ·
`MIN-VERK.md` það sem eigandinn þarf að gera

## v3: a world that has to be found out

- **Hidden physics** (`landnam/craft.py`): every material has six natures; working two together (mix, heat, shape, soak)
  gives a result that follows from fixed, seeded rules nobody is told. Abilities (gathering more, carrying, crossing
  water, digging, keeping food, healing, writing, a far-carrying voice) exist only as things beings have managed to make.
  How to make a thing is knowledge: it can be taught, and is lost if all who know it die. `rules.discovery = false`
  restores the v2 behaviour.
- **No words from our world**: each world gives its raw things and kinds of land made-up words; beings never see ours
  (`rules.strange_names`). The log and the page keep plain words, with a glossary.
- **Writing must be invented**: no words can be put on a place until someone has made a thing to write with.
- **Joint works**: `add` puts materials into a place; places many have added to grow greater and do more.
- **Upheavals**: quakes, floods and ashfall strike at random (`[events]`), besides drought and sickness.
