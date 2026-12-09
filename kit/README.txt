H31 O1 mentor kit (CPU-only replay of online conformal methods under delayed labels on public air-quality data).
Full instructions: MENTOR_RUNBOOK_H31.md (sent together with this folder). One-page checklist: MENTOR_CHECKLIST_H31.md.

Layout
  PREREG_O1.txt / PREREG_O1.sha256 ... frozen pre-registration and its hash (every script refuses to run on mismatch)
  KIT_SHA256SUMS.txt ................. sha256 (after CRLF->LF) of every kit file; checked by kit/self_check.py
  requirements.txt ................... pinned wheels with --hash (Python 3.11.9, x86-64 Windows or Linux)
  config/study_O1.json ............... methods, grids, seeds, selection rules
  config/data_manifest.json .......... dataset URLs, sizes, sha256, publisher md5
  vendor/ ............................ byte-identical copies of the frozen H31 P0 loaders/estimators + node lock
  kit/ ............................... fetch_data, prepare, smoke_test, pilot_check, select_params, run_matrix, metrics,
                                       self_check, env_capture, package_results, verify_archive (+ engine, methods, cells)
  run_steps.ps1 / run_steps.sh ....... one command per step, logs to <work>/logs/<step>.txt

Never edit any file of this kit. If something fails, send the log; do not patch the code.
