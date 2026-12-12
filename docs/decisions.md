# Decision Log

Format: ID · date · decision · reason. Newest at the bottom.

| ID | Date | Decision | Reason / alternatives |
|---|---|---|---|
| D-001 | 2026-12-12 | Framing: **fictional, military-style fleet** (bases, mission readiness), always labelled "commercial simulation data, fictional fleet". | Fits defence-sector target; honesty rule requires clear labelling. |
| D-002 | 2026-12-12 | Primary engine data: **N-CMAPSS**; C-MAPSS only for an FD001 + XGBoost sanity check. | Realistic flight profiles, fault-mode info, less overused. |
| D-003 | 2026-12-12 | **Fault-mode classifier** added to Phase 1 (predict failing module from sensors). Dataset label used only for training/evaluation. | Showing the ground-truth label as "diagnosis" would be misleading. |
| D-004 | 2026-12-12 | N-CMAPSS obtained from the mohyunho/N-CMAPSS_DL Google Drive mirror; official NASA S3 link returns 403. Integrity cross-checked against a second mirror (CRC32) and the paper. Kaggle cross-check dropped (not needed). | See `data_sources.md`. Avoids a new tool (`kaggle`) and an API key. |
| D-005 | 2026-12-12 | No login in v1. | Demo/portfolio scope; listed as a limitation. |
| D-006 | 2026-12-12 | All `docs/` and README in English. | Portfolio audience. |
| D-007 | 2026-12-12 | Git: repo `nabiz-fleet-readiness`, branch `main`, private until v1.0. Repo-local identity with GitHub noreply e-mail. | E-mail privacy. |
| D-008 | 2026-12-12 | Python env: `.venv` + `requirements.txt` (pinned), Python 3.13. | Same as previous project; simple. |
| D-009 | 2026-12-12 | Database: default SQL Server instance (`localhost`, SQL Server 2025 Developer, Windows auth), separate database for NABIZ. | Already installed; Windows auth avoids storing a password. |
| D-010 | 2026-12-12 | Docker installation deferred to Phase 5. | Only needed for packaging. |
| D-011 | 2026-12-12 | `h5py` added (tool rule 5.4 approved). | Required to read N-CMAPSS HDF5 files; no simpler alternative. |
| D-012 | 2026-12-12 | Data download via a small stdlib-only script that reads the remote zip with HTTP range requests and extracts single files. | Avoids downloading the full 15.8 GB archive; no extra tools (e.g. `gdown`). |
| D-013 | 2026-12-12 | **DS08d excluded**: file is truncated at source (identical CRC32 in both mirrors; padding opens it but HDF5 metadata is corrupt). | No intact copy available. |
| D-014 | 2026-12-12 | **DS02 excluded** from model training and fleet; engine pool = 90 unique engines from DS01, DS03–DS07, DS08a, DS08c. DS02 kept only as a literature benchmark (like C-MAPSS FD001). | DS02 duplicates DS01/DS03 engines (cropped above ~10,000 ft) with a conflicting split → double counting and leakage. Approved by user. |
