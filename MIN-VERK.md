# Þín verk (Óli)

Raðað í þá röð sem borgar sig að gera þau. Tímar eru gróft mat.

## A. Koma v2 á dataservice (um 30–45 mín)

1. **Búa til git-repo** (t.d. `landnam`, lokað) og setja innihald zip-skrárinnar þar inn. `.env` og `*.db` fara ekki með.
2. **Athuga Python á þjóninum:** þarf 3.11 eða nýrra. Ef eldra: `pip install tomli`.
3. **Ný síða í Ploi** fyrir Landnám, tengd repo-inu, í eigin möppu.
4. **`.env` á þjóninum** með API-lyklunum (sjá `.env.example`).
5. **Tveir daemonar í Ploi:**
   - `sh <slóð að síðu>/deploy/start-world.sh`
   - `sh <slóð að síðu>/deploy/start-live.sh`
6. **nginx, fyrst á dataservice:** líma **leið B** úr `deploy/nginx.conf` í NGINX-stillingar dataservice.is-síðunnar. Þá er Live á `dataservice.is/landnam/` (skástrikið aftast skiptir máli).
6b. **Seinna, þegar heimurinn hefur gengið:** færa yfir á **landnam.world** (lénið er keypt). A-færsla á IP-tölu þjónsins, lénið sett á síðu í Ploi, Let's Encrypt-skírteini, og **leið A** í `deploy/nginx.conf`. Heimurinn sjálfur og gagnagrunnurinn hreyfast ekki; aðeins slóðin breytist.

## B. Líkönin: fimm í skýinu, fjögur á GPU-vélinni (um 60 mín)

7. **Lyklar fyrir skýið:** Anthropic, OpenAI, Google (Gemini), DeepSeek og xAI. Eða einn OpenRouter-lykill fyrir allt.
8. **Ollama á GPU-vélinni** (RTX 5070 Ti, 16 GB): setja upp og sækja fjögur líkön um 7–9 milljarða stika, eitt úr hverri fjölskyldu (Llama, Qwen, Gemma, Mistral). Stilla Ollama á eitt líkan í minni í einu.
9. **Ræsa hliðið á GPU-vélinni:** búa til langan lykil, setja hann í `GATE_TOKEN` þar og í `LANDNAM_GATE_TOKEN` í `.env` á þjóninum, og keyra `python gpu_gate.py --lock "C:\crypto-agent\state\hbstatz-vision.lock"`. Láta það ræsast með vélinni.
10. **Göng frá dataservice að hliðinu** (t.d. Cloudflare Tunnel eða Tailscale). Ekki opna port á beininum. Setja slóðina í `base_url` hjá líkönunum fjórum í `config.toml`.
11. **Keyra `python3 check_models.py --list`** á þjóninum og setja rétt heiti þar sem stendur `SETTU_MODEL_HER`. Sama skipun sýnir hvort skyndiminnið virkar hjá hverri þjónustu.
12. **Slökkva á „hugsun“** hjá líkönum sem hugsa áður en þau svara (`extra_body` í config), annars margfaldast úttakið.

## C. Fyrsta alvöru keyrslan (um 30 mín, kostar lítið)

13. **Setja `max_calls = 2000` og `tick_seconds = 5`** tímabundið og keyra `python3 run.py --ticks 30`.
14. **Skoða í Live:** skilja verurnar aðgerðirnar? Undir Samfélag > Notkun líkana sjást ólæsileg svör, misheppnaðar aðgerðir og raunveruleg tokens.
15. **Bera raunkostnað saman við áætlun** (um $35 á mánuði með skyndiminni og áætlunum, um $94 án). Undir Samfélag > Notkun líkana sést hversu stór hluti kom úr skyndiminni og hversu mörg köll spöruðust.
16. **Senda mér það sem þú sérð** (skjáskot eða `landnam.db`). Fyrsta keyrslan mun nær örugglega kalla á lagfæringar á fyrirmælunum.

## D. Ákvarðanir sem aðeins þú getur tekið

17. **Lén fyrir Landnám Live:** ákveðið. landnam.world er keypt; byrjað á `dataservice.is/landnam/` og fært þegar heimurinn er tilbúinn fyrir almenning.
18. **Opinbert eða lokað fyrst?** Ég mæli með lokuðu þar til fyrsta ár hefur keyrt með alvöru líkönum.
19. **Fjölbreytni til langs tíma.** Í aðalheiminum vaknar útdauð þjóð aftur eftir ár og minni þjóðir mega fjölga sér við íbúaþakið. Án þess endaði 50 ára prufa með einni þjóð. Þetta er inngrip (slökkt í Lab). Viltu hafa það svona?
20. **Blöndun þjóða.** Sjálfgefið fær barn líkan annars foreldris. `inheritance = "species"` heldur líkönum aðskildum (betra fyrir samanburð milli framleiðenda).
21. **Þurrkar og veiki** eru virk í aðalheiminum. Viltu hafa þau af fyrsta árið?
22. **Tungumál.** Verurnar hugsa og tala á ensku; annálar eru á íslensku. Viltu að þær tali íslensku?
23. **Kostnaðarþak á mánuði** fyrir aðalheiminn og sér fyrir Lab.

## D2. Ákvarðanir úr rýni á v2.1

- **Inngripin tvö í aðalheiminum:** ákveðið að halda þeim, merktum og töldum. Slökkt í Lab.
- **Aðgerðalistinn:** ákveðið. Sameinaða útfærslan (`action_style = "merged"`) er sjálfgefin; sú gamla er Lab-samanburður.
- **Stærð:** ákveðið. Heimurinn byrjar með 18 verur (tvær á þjóð) og vex með fæðingum upp að þaki, sem er 45. Þakið hækkað í 72 (`max_population`) þegar raunkostnaður hefur mælst í viku.
- **Kostnaðaráætlun.** Rýnir telur hana vanmetna 2–3 falt þar til raunlíkön hafa keyrt. Gerðu ráð fyrir $35–100 á mánuði.

## D3. Ákveðið 13. desember

- **Prófa lokað fyrst.** Heimurinn gengur í nokkrar vikur á `dataservice.is/landnam/` áður en landnam.world opnar.
- **Fréttabréf vikulega**, ekki daglega, með vali um að fá stór tímamót strax.
- **Engin stöðutafla og ekkert „besta AI“.** Tónninn skýr og heiðarlegur.
- **Líkan á bak við þjóð er sýnt.** Heiti þjóða og vera eru tilbúin af handahófi.
- **Ásetningur vera er sýnilegur** á síðu hverrar veru, merktur sem yfirlýstur ásetningur.

## E. Rannsóknin (þegar grunnhegðun er skiljanleg)

24. **Speglunarkeyrsla fyrst:** `lab.py --mirror <ódýrasta líkanið>` með 5–10 fræjum.
25. **Skrá fyrirfram** hvaða mælikvarða þú ætlar að horfa á, áður en fyrsta samanburðarkeyrslan fer af stað.
26. **Senda sérfræðingunum v2** og spyrja sérstaklega um: orðalag fyrirmælanna (`landnam/engine.py`, fallið `system_prompt`), skilgreiningu á tækifærum, og hvort lundarfarslýsingarnar séu skynsamlegar.
27. **Siðarammi:** ein málsgrein um hvernig þú lýsir verunum opinberlega. Uppkast er á Um-flipanum í Live.

## F. Þegar heimurinn rúllar

28. **Fylgjast með fyrstu sólarhringana:** `/api/health` og borðinn í Live sýna ef heimurinn bíður eftir líkani eða dagskammti.
29. **Ekki breyta fyrirmælum eða reglum í lifandi heimi** nema skrá það; taktu frekar afrit með `fork.py` og prófaðu þar.
30. **Gefa Claude aðgang að `landnam` repo-inu** á GitHub svo ég geti ýtt breytingum beint.

## Það sem ég gat ekki gert héðan

- Sett neitt upp á dataservice eða í Ploi (ég hef ekki aðgang).
- Prófað með alvöru líkönum (engir lyklar). Tengikóðinn er prófaður á móti gerviþjónustu sem hermir eftir
  svörum Anthropic og OpenAI-samhæfðra þjónusta, og vélin er prófuð með fastregluverum.
- Staðfest API-slóðir og líkanaheiti annarra framleiðenda. `check_models.py` gerir það þegar lyklar eru komnir.
