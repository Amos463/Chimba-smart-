# ChimbaSmart RC3 — ripoti ya maboresho ya uhandisi

Tarehe: 28 Novemba 2026  
Msingi: `ChimbaSmart-Engineering-Source-2026-11-28-rc3`  
Aina: nyongeza ya source juu ya RC3; si tamko la production certification.

## Muhtasari wa mabadiliko yaliyofanywa

### 1. Uingizaji wa CSV wa drillholes

Imeongezwa endpoint `POST /projects/{pid}/drillholes/csv-import` na UI kwenye sehemu ya **Drillholes / Mashimo**. Inaingiza aina moja kwa wakati:

- `collar`: `hole_id,lat,lon,depth_m` na hiari `elevation_m,elevation_source,gps_accuracy_m,kind,crs`.
- `survey`: `hole_id,depth_m,azimuth_deg,dip_deg`.
- `assay`: `hole_id,from_m,to_m,value_num` na hiari `unit`.
- `lithology`: `hole_id,from_m,to_m,lithology`.

Ukaguzi unajumuisha UTF-8/BOM, header zinazokubalika, safu zinazokosekana/za ziada, aina za namba, mipaka ya lat/lon/depth/dip/azimuth, duplicate, interval overlap, urefu wa faili (10 MB), na mistari 5,000. Uingizaji wa seva ni transaction moja: hitilafu ya rekodi yoyote hufanya rollback ya batch nzima. Collar lazima iingizwe kabla ya survey/assay/lithology. Uingizaji una audit event na rekodi zinaingia kwenye typed database projections pamoja na `records` provenance.

**Mipaka:** hakuna wizard ya kuunganisha majina ya header yasiyo sanifu; tumia header zilizoandikwa kwenye UI. CSV import inahitaji mtandao. Offline capture ya kawaida inaendelea kama ilivyokuwa.

### 2. Ubora wa 3D Resource Block Model (exploratory)

Imeongezwa:

- **Top-cut** kwa `top_cut_grade_gpt`; thamani ghafi ya composite inabaki kwenye `uncapped_grade_gpt`, na grade iliyotumika kwenye estimator iko `estimated_grade_gpt`.
- **Leave-one-composite-out IDW cross-validation** yenye n, ME, MAE, RMSE na predictions.
- **Cut-off sensitivity table**: blocks, volume, tonnes, contained gold na average grade kwa kila cut-off.
- **Density kwa lithology** kupitia `density_by_lithology`, mfano `{"ORE":2.85,"WASTE":2.65}`. Kwa kuwa estimator ya sasa huchagua domain moja kwa run, density ya domain iliyochaguliwa lazima iwepo kwenye ramani; haitarudi kimyakimya kwenye scalar density ikiwa ramani imetolewa lakini domain haipo.
- Result/UI imeongezwa kuonyesha top-cut, CV metrics na sensitivity table.

**Mipaka ya kisayansi:** CV hii ni diagnostic ya composites, si independent-hole CV; composites za shimo moja zinaweza kuathiriana. CV inatumia IDW hata kama block estimate imechaguliwa kuwa kriging. Top-cut threshold ni chaguo la mtaalamu, haijakokotolewa kiotomatiki. Density map ni thamani za mtumiaji, si vipimo vya maabara. Haya bado ni matokeo ya uchunguzi, si Mineral Resource/Reserve estimate.

### 3. Chanzo cha elevation ya collar

Imeongezwa `elevation_source` kwenye collar: `phone_gps`, `dgps`, `dem`, `total_station`, `unknown`. UI ina uchaguzi wa chanzo; CSV inaweza kuleta chanzo hicho. Migration `0011_collar_elevation_source` inaongeza safu yenye default `unknown` kwa rekodi za zamani. Resource model sasa inaonya wazi collars zenye source `unknown` au `phone_gps` na kuonyesha idadi yake.

**Tahadhari:** kuweka `dem` au `dgps` ni metadata ya chanzo tu; programu haijathibitisha ubora wa DEM, vertical datum, geoid, survey calibration wala usahihi wa elevation. Mtumiaji lazima ahakiki chanzo halisi.

### 4. Injini zinazoonekana kwenye UI

`orientation` na `downhole_composite` zimeongezwa kwenye engine selector na readiness inazihesabu kama zinapatikana kwenye app. Sasa injini 9 zenye adapter zinazotumika zinaweza kuchaguliwa kwenye UI; PyGSLIB inabaki wazi kuwa BLOCKED na haijaonyeshwa kama injini inayoweza kuendeshwa.

pyGIMLi imewekewa matokeo yanayoitwa wazi `forward_simulation_only`, `inversion_supported=false`; UI inaeleza kuwa haifanyi inversion ya data halisi. Hii ni muhimu ili simulation isichanganywe na tafsiri ya vipimo vya field.

### 5. Ukaguzi wa dependencies na engine worker

`backend/Dockerfile.engines` sasa hufanya `pip check` na lazima ipite `scripts/verify_engines.py --require-all` wakati wa kujenga image. Build itashindwa badala ya kutoa engine-worker image ikiwa maktaba ya hiari haipo, ina mgongano wa dependencies, au smoke test ya maktaba halisi inashindwa. `scripts/codespaces_verify.sh` sasa inajaribu kusakinisha requirements za open-source engines, `pip check`, na kukataa skipped engine tests.

**Muhimu:** Docker build na maktaba halisi hazikuendeshwa hapa. Kwa hiyo GemPy, LoopStructural, PyKrige, pyGIMLi na compatibility ya pamoja bado hazijathibitishwa na kazi hii; gate mpya itatoa ushahidi kwenye Codespaces/CI.

## Faili kuu zilizobadilishwa

- `backend/app/csv_import.py` — parser/validator ya CSV.
- `backend/app/main.py` — endpoint ya atomic CSV import, UI engine availability.
- `backend/app/models.py`, `backend/app/typed.py` — elevation source na duplicate survey depth guard.
- `backend/migrations/versions/0011_collar_elevation_source.py` — migration.
- `backend/app/engines/resource.py` — top-cut, cross-validation, sensitivity, lithology density, elevation-source warnings.
- `backend/app/engines/__init__.py` — pyGIMLi output semantics.
- `frontend/index.html`, `frontend/field-workflows.js`, `frontend/app.js` — CSV UI, elevation source, engine options/results, error details.
- `backend/tests/test_csv_import.py`, `backend/tests/test_resource_estimation.py` — tests mpya.
- `scripts/verify_engines.py`, `scripts/codespaces_verify.sh`, `backend/Dockerfile.engines` — acceptance gates.

## QA/QC ya downhole assays — haijakamilika

Hili halijafichwa: QA/QC iliyopo RC3 inatathmini QA roles kwenye `Assay` za sampuli huru. `Interval` za downhole assay hazina modeli kamili ya blank/standard/duplicate/certificate/batch/waiver inayotumika kwenye estimator. Kwa hiyo `build_composites` na `estimate_blocks` bado haziwezi kuthibitisha QA/QC ya kila downhole assay interval kabla ya ku-composite. Matokeo ya estimator lazima yaendelee kuonyesha tahadhari hii. Haitoshi kuweka checkbox au status ya bandia; inahitaji data model, ingestion, QA rules, waiver/audit workflow, migration, tests na kuunganisha filtering ndani ya composites.

## Engine acceptance — hali ya ushahidi

| Engine | Hali baada ya mabadiliko | Kinachohitajika kuthibitisha |
|---|---|---|
| Trend2D | Adapter ipo | Regression suite ya backend/CI |
| Orientation | Sasa inachaguliwa UI | API/UI run kwa data halisi |
| IDW 2D | Adapter ipo | Regression suite |
| DownholeComposite | Sasa inachaguliwa UI | API/UI run na intervals za mine pilot |
| PyKrige | Adapter ipo; 3D path ya hiari | PyKrige 1.7.3 2D + 3D real-library CI |
| Resource Block Model | Top-cut/CV/sensitivity/density improvements zimeongezwa | Domain geology, density lab, QA/QC downhole, independent-hole validation na geologist review |
| GemPy | Adapter ipo | GemPy 2026.0.3 synthetic + drillhole integration acceptance kwenye engine image |
| LoopStructural | Adapter ipo | LoopStructural 1.12.0 synthetic + drillhole integration acceptance kwenye engine image |
| pyGIMLi | Forward simulation pekee | pyGIMLi 1.6.1 forward smoke test; inversion haipo |
| PyGSLIB | BLOCKED | Usijumuishe mpaka runtime inayotegemewa na legal review ipatikane |

## Vipimo vilivyotekelezwa hapa

- `python -m compileall -q backend/app backend/migrations backend/tests`: PASS.
- `node --check` kwa `frontend/app.js`, `frontend/field-workflows.js`, `frontend/sw.js`, `frontend/capacitor-bridge.js`: PASS.
- Alembic SQLite `upgrade head`: PASS, ikiwa ni pamoja na migration 0011.
- Alembic `check`: PASS — hakuna schema drift.
- `tests/test_resource_estimation.py` + `tests/test_csv_import.py`: 36 PASS, 1 SKIP. Ili kuweza kupakia app test fixtures kwenye mazingira haya, test run ilitumia bcrypt import stub ya muda; targeted tests hazikujaribu password hashing/authentication.
- Resource estimator manual synthetic run: 210 blocks; top-cut ilikata composites 20; CV n=60, MAE takriban 0.0250 g/t; sensitivity rows 4; density iliyotumika 2.9 t/m³.

## Vipimo ambavyo havikuthibitishwa hapa

- Full backend/API/security suite: haikupita hapa kwa sababu `bcrypt` haipo kwenye runtime hii; test stub ilitumika kwa targeted tests pekee. Jaribio pana lenye stub lilianguka kwenye authentication tests kwa sababu stub haiwezi kuthibitisha password; hilo si ushahidi wa bug ya application wala PASS ya security.
- PostgreSQL/PostGIS integration, Docker image build, Redis/RQ live worker, server-side engine execution/persistence.
- GemPy, LoopStructural, PyKrige, pyGIMLi library imports na real calls katika runtime hii (maktaba hazijasakinishwa hapa).
- Android/PWA device acceptance, offline sync, pilot ya mgodi, vertical datum/DGPS/DEM validation.

## Hatua zinazobaki kwa Codespaces / seva

1. Endesha `scripts/codespaces_verify.sh` kwenye environment yenye network na RAM ya kutosha. Optional scientific dependencies sasa ni sehemu ya acceptance gate.
2. Jenga `engine-worker` image. Dockerfile itafanya `pip check` na real-library synthetic tests; ikiwa build itashindwa, usipandishe image.
3. Endesha Postgres/PostGIS migration na API/Redis/worker integration tests; thibitisha job ya kisayansi imehifadhi result na input hash kwenye DB.
4. Fanya end-to-end import ya CSV nne, kisha kagua mashimo, assay intervals, elevation source na result outputs.
5. Kabla ya mine pilot: kamilisha downhole QA/QC integration, density measurements, independent-hole CV, geological domain review na uthibitishaji wa vertical datum.
6. Hifadhi backups na test restore; tumia secrets/domain/HTTPS za production; kisha geologist/mine-team pilot sign-off.

**Uamuzi:** RC3 imeboreshwa kwa workflows na diagnostics muhimu na imepata migration/tests za local. Bado si “production-ready” wala si certified resource estimator. Engine-worker build gate sasa inazuia kupeleka maktaba zisizopimwa; matokeo ya Codespaces/CI ndiyo yatakayothibitisha kama maktaba zote zinaweza kusakinishwa pamoja.
