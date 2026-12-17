# OUTCOME — Weekly ETF Review (EU)

**Doel:** elke donderdag vóór 08:00 (NL-tijd) een correct, helder NL/EN-rapport over een regelgebaseerde
modelportefeuille van Europese UCITS-ETF's bij de lezers.

**Klaar als** (automatisch getoetst):
- de wekelijkse run is geslaagd en het rapport verzonden, of de eigenaar kreeg een waarschuwing (`v2-weekly.yml`);
- waarde = posities × koers + kas, tot op de cent, voor elke week in de historie (`acceptance.yml`);
- het rapport is maximaal 4 pagina's, zonder interne termen, en elk getal in de tekst staat in de berekende feiten (`acceptance.yml`);
- de regels houden zich aan de limieten van `v2/policy.yml` (`acceptance.yml`);
- geen marktinformatie ouder dan 10 dagen; geen hard gecodeerde markt- of beleidsteksten.

**Alleen met akkoord van de eigenaar:** naar lezers versturen (`v2/delivery.yml` → `live`) · ontvangers wijzigen ·
beleggingsregels of benchmark wijzigen (`v2/policy.yml`) · fondsen toevoegen aan of verwijderen uit de kern.

**Status:** zie de laatste run van *Weekly ETF Review (v2)* en de uitkomstmonitor in `market-predictions/control-plane`.

## Besluiten
- 2026-11-15 — Inflatieregel live (HICP ≥ 3% en stijgend → obligatiekern in IBGS). Positionering: meedoen met de markt, grote verliezen beperken; geen alfa-belofte.
- 2026-11-15 — Vaste kern (VWCE + EUNA) blijft; benchmark 70% VWCE / 30% EUNA; IWDA en SXR8 alleen referentie.
- 2026-11-15 — Werkwijze: uitkomst-eerst (dit bestand + `AGENTS.md`); oude opzet gearchiveerd in branch `archive/v1-pre-outcome-model-2026-11-15`.
- 2026-11-14 — Herbouw v2; startportefeuille 14 aug 2026; gratis data (Yahoo + Alpha Vantage); automatisch versturen; proefperiode alleen naar eigenaar.
- 2026-12-14 — Kansenradar (alleen informatie): top 5 + 5 radarkandidaten + max. 6 eigen thema's (bevestigd door eigenaar 14-12), wekelijks vastgelegd voor een 13-wekencontrole. AI-tekst heeft een lengtebudget. Normale week ≤ 4 pagina's, drukste week ≤ 5 (besluit eigenaar).
- 2026-12-14 — Pilot kansenradar 2.0 (alleen informatie; eigenaar koos "eerst een pilot in ETF EU"): Claude stelt wekelijks vooruitkijkende theses op uit genummerd openbaar nieuws en data (vast schema: aanleiding met bron, oorzaak-gevolgketen, wat is ingeprijsd, kans tegen VWCE, horizon, weerlegging), 3 onafhankelijke runs + rode team; de code weigert kaarten zonder geldige bron of buiten het universum. Elke these wordt vastgelegd en op de horizon gescoord; schaduwportefeuille tegen de momentumradar. Drempel na het rode team 52% (eigenaar, vóór de start). Evaluatie vooraf vastgelegd in `v2/thesis.yml` (start 16-12-2026, na 26 weken en ≥ 30 gescoorde theses). Tabel 'Thema's die we volgen' vervangen door de theses; de eigen thema's zijn nu input voor Claude.
- 2026-12-14 — Kansenradar na 10 iteraties (vóór de start op 16-12): 3 runs elk met een eigen invalshoek (overeenstemming niet meer vereist), nieuwe theses alleen op fondsen buiten de portefeuille, basiskans per fonds als ijkpunt voor het rode team, elk getal in een kaart moet in de invoer staan, volledige kaarten (NL/EN) als pdf-bijlage bij de mail, schaduwportefeuille gewogen naar voorsprong (de te toetsen beslisregel), extra maatstaf: een naïeve trendvoorspelling.
- 2026-12-14 — Onderbouwing per these (pdf-bijlage) alleen in het Engels, Claude's eigen woorden zonder vertaalstap (eigenaar: "ja"); het weekrapport blijft NL + EN.
- 2026-12-14 — Vervangdrempel getoetst (vooraf vastgelegd in `v2/research.py`, 2016–21 ontwerp / 2022–26 toets): 20, 15, 10, 5 en 15 met top 10 waren in de toetsperiode allemaal slechter dan 25, met meer wissels. Volgens de vooraf vastgelegde regel blijft de drempel 25 (`v2/evidence/research_margin_20261214.json`).
- 2026-12-14 — Breder aanbod getoetst (vooraf vastgelegd in `v2/research.py`; 21 sectorfondsen en 11 landen/regio's, allemaal gecontroleerd; totaalrendement): met sectoren, met regio's of met beide was de alfa in de toetsperiode 2022–26 lager dan met het huidige aanbod (+1,17 / +1,27 / −0,69 tegen +1,88%/jr). Volgens de vooraf vastgelegde regel blijft het aanbod voor de momentumregels ongewijzigd (`v2/evidence/research_broaden_20261214.json`).
- 2026-12-14 — De 32 gecontroleerde sector- en regiofondsen komen in een aparte radargroep (eigenaar: "alleen voor de kansenradar"): Claude mag er theses op maken en ze tellen mee in de schaduwportefeuille; de momentumregels rangschikken of kopen ze nooit. Theses, basiskansen en schaduwportefeuille rekenen voortaan met totaalrendement (inclusief dividend, `v2/state/prices_tr.csv`).
- 2026-12-14 — Kansenradar pilot 3 (eigenaar: "We nemen alle aanbevelingen over" na een onafhankelijke review; vervangt pilot 2 vóór de start op 16-12): blinde weekscore van Claude voor alle fondsen zonder koersen (4 weken, 3 runs), gemeten tegen momentum en het recente verleden (primaire maatstaf, oordeel na 52 weken; na 26 weken alleen procescontrole); geen kansbereik in de prompt; rood team 3x zonder de kans van de analist te zien, met broncontrole; eindkans = vaste mix van Claude en het afgezwakte verleden; 'afgewezen' en 'geen plek' apart; geen terugval op een ander model; breder nieuws. Tweede model (Codex) ingebouwd maar uit (keuze eigenaar).
