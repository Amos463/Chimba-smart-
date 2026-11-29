# ChimbaSmart RC3 — nyongeza za hardening na vizingiti vya acceptance

Tarehe: 28 Novemba 2026. Hii ni nyongeza ya ukaguzi wa PDF `ChimbaSmart rc3: Mapungufu na kazi za kufanya`.

## Marekebisho yaliyofanywa katika source hii

1. Script ya root `RUN_CHIMBASMART_CODESPACES.sh` imefanywa kuwa lightweight: Python 3.12 + core backend tests + SQLite migrations + shell syntax pekee. Haijengi Docker engine image, haipakui maktaba nzito za GemPy/LoopStructural/pyGIMLi, haifanyi Chromium e2e wala Android build. Hizo ni kazi za GitHub Actions ili kupunguza matumizi ya diski ya Codespaces. Script inakataa kuanza ikiwa nafasi huru ni chini ya 3 GB.
2. Tests zimeongezwa kuthibitisha kuwa estimator inakataa density isiyotolewa, inaonyesha chanzo cha density, na inatumia density ya lithology bila fallback ya kimyakimya.
3. Test imeongezwa kuthibitisha leave-one-hole-out: kila fold inaondoa composites zote za shimo husika.
4. CSV tests zimeongezwa kwa `nan`, `inf`, `-inf` na assay hasi.

## Mambo yaliyopo kwenye RC3 na yanayohitaji uthibitisho

- `StrictFiniteModel` tayari ina `allow_inf_nan=False`; lazima API/CSV tests ziwe kijani kwenye CI.
- Login limiter tayari hutumia mchanganyiko wa username+IP na IP, na production fail-closed bila Redis. Tests za security zinahitaji kuthibitishwa na CI.
- Resource estimator tayari inatumia leave-one-hole-out IDW diagnostic; bado si independent-hole validation ya kitaalamu wala kriging cross-validation.
- Density ya domain inahitajika wazi na default 2.7 haipaswi kutumika kimyakimya.

## Bado haijatatuliwa — usitangaze kuwa imekamilika

1. UI/PWA haina workflow kamili ya kusahihisha rekodi na `tengua rekodi ya mwisho` yenye historia inayoonekana. Conflict resolution si mbadala wa edit/undo kwa mtumiaji wa shambani.
2. QA/QC ya assay za drillhole intervals (blank, certified standard, duplicate, batch, waiver) bado haijaunganishwa kwenye estimator; `qa_qc_of_downhole_interval_assays_not_yet_integrated` inabaki wazi kwenye output.
3. Elevation source ni metadata; uthibitisho wa DGPS/total station/DEM na datum ya survey unahitaji utaratibu wa field na mjiolojia.
4. Lithology domain si wireframe; variogram selection/diagnostics, anisotropy na spatial validation ya kitaalamu bado hazijakamilika.
5. Benchmark ya known-answer iliyotajwa kwenye PDF inahitaji kuwekwa CI kama acceptance yenye tolerance iliyoidhinishwa na mjiolojia.
6. GemPy 2026.0.3, LoopStructural 1.12.0, pyGIMLi 1.6.1 na PyKrige 1.7.3 lazima zijengwe/ziendeshwe kwenye engine CI image; `pip check`, smoke tests na `engine-verification-report.json` ndiyo ushahidi unaohitajika. Hapa hazijathibitishwa.
7. PyGIMLi bado ni forward simulation tu; isiwasilishwe kama inversion ya ERT field data.
8. P2 (leseni, privacy/terms, payment adapter, refresh-token replay detection, Flutter sample separation, geologist review, HTTPS/monitoring) bado haijakamilika.

## Vigezo vya kuendelea

- Codespaces: endesha `./RUN_CHIMBASMART_CODESPACES.sh`; lazima imalize kwa PASS na ibaki na zaidi ya 3 GB disk free.
- GitHub Actions: Backend CI, Engine CI, PWA e2e na Android build zote ziwe green kwenye commit moja. Engine CI itoe `engine-verification-report.json`; marekebisho yote ya report yafanywe kabla ya kuidhinisha worker.
- Server: fuata `docs/PILOT_RUNBOOK.md`; usianze na engine-worker kwenye server yenye RAM 4 GB. Jaribu backup+restore kwenye mashine tofauti, attachments, `/ready=200`, SMTP na HTTPS.
- Field pilot: APK kwenye angalau simu mbili; jaribu GPS, kamera, offline/airplane mode, restart, sync na data conflict.
- Tani/grade: usitumie kwa maamuzi ya uzalishaji hadi QA/QC, geological domain, density, survey datum na benchmark vikubaliwe na mjiolojia.

## Uamuzi

Hii ni hardening ya source na test coverage; si uthibitisho wa production readiness. Pilot ya kukusanya data inaweza kuendelea tu baada ya P0 za PDF na acceptance za CI/server/device kutimia. Makadirio ya tani/grade yanabaki exploratory.
