# Final implementation plan

This plan tracks remaining work by evidence and dependency. It is not a completion claim.

## Immediate code/CI work

1. **PASS** — Reconcile overview, commercial audit, data contract and engine documentation with implementation and PyGSLIB source findings.
2. **PARTIAL** — Add GitHub-hosted CI for core backend, optional engine smoke tests, Flutter Android and Flutter web builds. YAML parses locally; GitHub execution still requires a push/Actions runner.
3. **PARTIAL** — Add stronger Flutter offline repositories, versioned schema and API lifecycle; keep PWA as existing primary field client until equivalent tests pass.
4. **PARTIAL** — Expand pyGIMLi from forward modelling to measured-data inversion using synthetic reference cases.
5. **PARTIAL** — Validate the new GemPy multi-surface/mesh export, LoopStructural surface extraction and PyKrige 3-D ordinary-kriging path in the isolated Python 3.12 engine image.
6. **PARTIAL** — Extend the exploratory drillhole block model with downhole QA/QC linkage, geological wireframe constraints, density domains, variography review, uncertainty, cross-validation and block export.
7. **BLOCKED** — PyGSLIB isolated runtime: needs an official compatible Linux build or maintainers' supported Python/NumPy recipe, plus a resolved VTK/HDF5/GFortran stack.

## Runtime and release gates

8. **NOT RUN** — Actual API → Redis → isolated worker → persisted job acceptance; worker restart/crash/retry and Redis/database recovery.
9. **NOT RUN** — Browser PWA offline capture, forced termination/restart, interrupted attachments, conflict recovery, multi-device pull/push.
10. **NOT RUN** — Full project/database/PostGIS/attachments backup and clean restore with API checks.
11. **BLOCKED** — Android real-device field acceptance and production signature; owner signing material is required.
12. **BLOCKED** — iOS release build/signing requires macOS/Xcode and owner Apple credentials.
13. **BLOCKED** — Tanzania authorized field pilot, qualified geological review, and customer acceptance.
14. **BLOCKED** — Commercial legal clearance for EUPL/GPL components, PyGSLIB mixed license, dependency transitive notices and privacy terms.

## Release decision

Do not label the product commercially ready until steps 6-12 have signed evidence and the remaining PARTIAL requirements have acceptance criteria.

## v0.5.0-rc2 source-work checkpoint

Implemented in this source tree: `resource_block_model` engine (minimum-curvature desurvey, length-weighted downhole composites, selected lithology-domain filtering, 3-D IDW and optional PyKrige ordinary-kriging block interpolation, tonnes/contained-gold arithmetic and explicit warnings); PWA offline drillhole capture forms; rotatable 3-D block preview; resource worker routing; Redis fail-closed production login throttling; SMTP password recovery; six resource-engine unit tests plus one skipped optional PyKrige test; two Redis limiter tests. These changes still require full Codespaces suite, isolated worker acceptance, Android browser/device testing and independent geological validation. See `docs/RESOURCE_BLOCK_MODEL.md`.
