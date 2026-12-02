# Known limitations and pilot gates

- No mine/field dataset has been supplied and independently tested for this
  completion task. Synthetic tests are not scientific field validation.
- No competent-person or independent geological/geophysical review has been
  completed. Exploratory blocks, tonnage and contained metal are not Mineral
  Resources or Reserves.
- PyGSLIB remains blocked by reproducible Python/native compatibility and
  licensing/redistribution constraints.
- The PWA is the primary UI. Flutter is preserved as a capture-focused
  alternative; full feature parity and Flutter compilation must not be claimed.
- ERT measured-data inversion is tested on synthetic measured-data-shaped
  inputs only. Field error models, electrode contact quality and geology-aware
  interpretation require geophysical review.
- Stored structural measurements do not yet constitute a complete
  auto-generated geological constraints workflow for every GemPy/LoopStructural
  case.
- Docker availability, physical deployment, load/performance limits and
  disaster recovery must be verified on the actual pilot host. Do not procure
  paid infrastructure as part of this source task.
- Attachment backup/restore and retention need an operational rehearsal. The
  database and attachment volume must be backed up together.
- Redis job durability/recovery policy and worker retry after host failure need
  an operational acceptance test.
- Engine reports can include recorded metadata and diagnostics; independent
  review signatures/evidence are not equivalent to a machine status field.
- CI can verify builds and controlled service behavior but does not certify
  security, scientific accuracy, regulatory compliance or commercial readiness.
