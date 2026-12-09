#!/usr/bin/env bash
# Usage: bash run_steps.sh <step> ; steps in order: env smoke fetch prepare pilot | (after GO) select matrix selfcheck metrics package
# Paths below are the defaults of MENTOR_RUNBOOK_H31.md section 5; edit only these three lines if your disks differ.
set -euo pipefail
DATA="${H31_DATA:-$HOME/h31_data}"
WORK="${H31_WORK:-$HOME/h31_work}"
OUT="${H31_OUT:-$HOME/h31_out}"
WORKERS="${H31_WORKERS:-4}"
KIT="$(cd "$(dirname "$0")" && pwd)"
PY="$KIT/.venv/bin/python"
mkdir -p "$DATA" "$WORK/logs" "$OUT"
log() { "$PY" -I "$@" 2>&1 | tee -a "$WORK/logs/$STEP.txt"; return "${PIPESTATUS[0]}"; }
STEP="$1"
case "$STEP" in
  env)       log "$KIT/kit/env_capture.py" "$WORK" ;;
  smoke)     log "$KIT/kit/smoke_test.py" "$WORK/smoke" ;;
  fetch)     log "$KIT/kit/fetch_data.py" "$DATA" ;;
  prepare)   log "$KIT/kit/prepare.py" "$DATA" "$WORK" ;;
  pilot)     log "$KIT/kit/pilot_check.py" "$DATA" "$WORK" "$WORK/smoke" --workers "$WORKERS" ;;
  select)    log "$KIT/kit/select_params.py" "$WORK" --workers "$WORKERS" ;;
  matrix)    log "$KIT/kit/run_matrix.py" "$WORK" --workers "$WORKERS" ;;
  metrics)   log "$KIT/kit/metrics.py" "$WORK" ;;
  selfcheck) log "$KIT/kit/self_check.py" "$DATA" "$WORK" ;;
  package)   log "$KIT/kit/package_results.py" "$DATA" "$WORK" "$WORK/smoke" "$OUT" ;;
  *) echo "unknown step $STEP"; exit 2 ;;
esac
