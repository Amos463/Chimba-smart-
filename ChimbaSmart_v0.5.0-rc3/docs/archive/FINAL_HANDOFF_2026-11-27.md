# ChimbaSmart — handoff ya uhandisi, 27 Novemba 2026

## Uamuzi wa sasa

Hiki ni kifurushi cha chanzo kilichounganishwa na kufanyiwa hardening ya ziada juu ya RC2. **Si toleo lililothibitishwa kwa uzalishaji wa kibiashara, si app iliyothibitishwa field, na si mfumo wa kutoa Mineral Resource/Reserve statement.** Hali hii imewekwa wazi kwa sababu baadhi ya majaribio yanahitaji runtime, seva, vifaa na data halisi ambazo hazipo kwenye mazingira ya ukaguzi.

## Kazi za chanzo zilizopo

- Backend ya FastAPI yenye akaunti, access/refresh sessions, project membership/RBAC, audit events, sync push/pull, conflict records, attachment handling, QA waivers, reports na jobs.
- Dataset builder yenye CRS projection, sample/assay association na QA/QC ya sample assays (blanks, standards, duplicates, detection qualifiers na waivers).
- PWA ya offline capture yenye IndexedDB queue, drillhole capture, sample/assay QA workflows, sync, conflict review, attachment upload na exploratory 3D preview.
- Scientific engine registry kwa trend, orientation, IDW, downhole compositing, PyKrige, GemPy, LoopStructural, pyGIMLi adapter na exploratory 3D block model. Engine availability na scientific limitations zimeandikwa kwenye registry na reports.
- Flutter foundation tofauti na PWA: SQLite local queue, GPS, field forms, camera attachment capture, foreground push/pull/attachment sync na refresh-token retry. Bado haijafikia parity na PWA.
- Capacitor Android wrapper hutumia PWA ya `frontend/`; si Flutter APK. Flutter source ni project tofauti.

## Hardening iliyofanywa 27 Novemba

- Desurvey inakataa collar depth/coordinates zisizo finite au zisizo sahihi, survey depth zisizopanda, survey nje ya collar depth, azimuth nje ya 0–360 na dip nje ya −90..+90.
- Compositing inakataa assay intervals zenye kina kisicho sahihi, nje ya end-of-hole, au overlaps.
- Lithology intervals zinakaguliwa kwa kina, urefu na overlap kabla ya midpoint-domain selection.
- Regression tests mpya zimeongezwa kwa survey/assay/lithology edge cases.
- Flutter: survey station capture, collar type, GPS optional kwa downhole records, persistent sample photo storage, attachment upload, project sync helper, refresh token handling na stable per-install device identifier.
- Flutter DB upgrade kutoka schema v1 sasa pia huunda `sync_state` inayohitajika kwa device ID na sync cursor.
- License placeholder imebadilishwa kuwa taarifa ya wazi kwamba hakuna project-level license grant iliyochaguliwa.

## Ushahidi wa majaribio yaliyofanyika hapa

| Jaribio | Matokeo |
|---|---|
| `backend/tests/test_resource_estimation.py` kwenye isolated pytest run | 10 passed, 1 skipped |
| Python `compileall` ya backend app/migrations/tests | PASS |
| Node syntax ya PWA/service worker/field workflows/Capacitor bridge/staging script | PASS |
| Shell syntax ya scripts | PASS |
| SQLite Alembic upgrade hadi `0010_user_email` | PASS |
| `alembic check` | PASS — hakuna schema drift |
| ZIP integrity ya source input | PASS (archive source ya awali; final package integrity itathibitishwa wakati wa kufunga) |

## Majaribio ambayo hayakufanyika

- Full backend pytest suite: bcrypt 4.3.0 haipo; package index haikufikika. Hakuna password-hashing shim iliyotumika.
- PyKrige 3D ordinary kriging runtime: package haipo.
- GemPy, LoopStructural na pyGIMLi runtime: hazijasakinishwa/kuendeshwa kwenye mazingira haya.
- Flutter analyze/test/build: Flutter SDK haipo.
- Playwright/browser E2E: haijaendeshwa.
- Docker/PostgreSQL/PostGIS/Redis integration na worker crash/retry: havijaendeshwa hapa.
- Android APK/AAB build, production signing, device test, backup ya DB+attachments restore na Tanzania mine pilot: havijafanyika hapa.

## Kazi muhimu ambazo bado ni release gates

### Sayansi na jiolojia

1. Kuunganisha assay QA/QC ya downhole intervals na estimator; kwa sasa QA/QC ya sample assays haimaanishi kwamba downhole interval assays zote zimehakikiwa.
2. Kuongeza interpreted 3D geological wireframes/faults/folds na kuvitumia kukata/ku-constrain block model; lithology midpoint domains peke yake si geological solid modelling.
3. Kufanya variogram fitting/review, directional continuity, anisotropy, cross-validation, swath plots, uncertainty, density domains na reconciliation kwa data halisi.
4. Kuongeza/kuhakiki measured-data geophysical inversion ya pyGIMLi; adapter iliyopo si ushahidi wa geophysical inversion iliyothibitishwa.
5. PyGSLIB bado haijaunganishwa kwa runtime inayorudiwa na license provenance yake ina vikwazo.
6. Mwanajiolojia mwenye sifa ahakiki data, interpretation, modelling assumptions na matokeo. Hakuna synthetic data inayoweza kuchukua nafasi ya hili.

### Bidhaa na uendeshaji

1. Kukamilisha Flutter project onboarding/login/project selection, conflict UI, background sync/retry, offline map, 3D viewer na backup/restore; sasa ni foundation, si client kamili.
2. Kuendesha full backend tests kwa pinned dependencies bila shims, browser E2E na tests za worker queue.
3. Kufanya PostgreSQL/PostGIS/Redis deployment na HTTPS, secrets, monitoring, retention, backup/restore ya database pamoja na attachments.
4. Kutengeneza Android APK/AAB kwa production signing key ya mmiliki na kujaribu kwenye vifaa halisi.
5. Kufanya pilot ya migodi Tanzania yenye idhini, data halisi, weak-network tests, GPS/camera/storage/battery checks na user acceptance.
6. Kuchagua project license, kuandaa Dart/native SBOM na third-party notices, na kupata legal/privacy review.

## Hatua za mmiliki

- Kutoa production secrets kwa njia salama: database, Redis, JWT, SMTP na hosting; usiziweke kwenye source code.
- Kuchagua domain, HTTPS/reverse proxy, backup location na access policy.
- Kutengeneza na kuhifadhi Android keystore; usishiriki private signing key.
- Kuchagua leseni ya mradi baada ya legal review ya GemPy EUPL, PostGIS/GPL, psycopg LGPL na dependencies nyingine.
- Kutoa sera ya faragha, retention, consent na taratibu za data za wafanyakazi/field teams.
- Kuratibu geologist/Competent Person review na pilot ya mgodi.

## Tahadhari ya matumizi

- 3D block output iliyopo ni exploratory interpolation; tonnes na contained gold ni hesabu za blocks zilizokadiriwa kwa assumptions zilizowekwa na mtumiaji.
- Haitoi Inferred/Indicated/Measured classification, Mineral Resource/Reserve, JORC au NI 43-101 statement.
- Usitumie matokeo ya synthetic test kama ushahidi wa deposit halisi, usiuze au kuchapisha kama resource estimate.
