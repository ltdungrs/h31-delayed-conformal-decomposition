# h31-delayed-conformal-decomposition

Release package for the paper "What controls online conformal interval quality under delayed reference labels?
A pre-registered decomposition on low-cost air-sensor and air-quality forecasting data".
STATUS: public release accompanying the manuscript; the tag cited in its Data accessibility statement is the version the paper refers to.

Layout
- kit/ ............ frozen run kit: PREREG_O1.txt (+ .sha256), config/study_O1.json, config/data_manifest.json,
                    vendor/ (loaders, point models, node lock), kit/ (fetch, prepare, smoke, pilot, select, matrix,
                    self_check, metrics, package, verify_archive), pinned requirements.txt, run_steps.ps1/.sh.
- results/run_archive/ .... the unblinded run (cells/*.csv per-block records, selections.json, self_check_report.json,
                    analysis_O1.json, analysis_summary.txt, env.json, logs/, archive SHA256SUMS).
- results/unblind_checks/ . archive verification, byte-identical metrics re-run, PREREG s4 readings script + stdout.
- paper/ .......... scripts s00-s06 + run_all.py, generated tables/figures, stdout of every step (out/),
                    trace_numbers.tsv (every number of the paper -> stdout line), reference metadata (refs/raw = API
                    responses), manuscript source.

Data: the three public datasets are NOT redistributed. kit/kit/fetch_data.py downloads them from the URLs in
kit/config/data_manifest.json and checks the SHA-256 (and Zenodo md5) of every file.

Reproduce the paper numbers from the stored results (no dataset download needed):
    python -I paper/scripts/s02_exploratory_and_recompute.py <paper_dir> results/run_archive/analysis_O1.json results/run_archive kit
(see paper/scripts/run_all.py for the full order and arguments). Reproduce the run itself: kit/README.txt.

Licence: code MIT (LICENSE). Datasets keep their upstream licences.
Integrity: SHA256SUMS lists every file of this folder except itself; check with `sha256sum -c SHA256SUMS`.
