# Usage: powershell -ExecutionPolicy Bypass -File run_steps.ps1 <step>
# steps, in this order: env smoke fetch prepare pilot | (after GO) select matrix selfcheck metrics package
# Defaults follow MENTOR_RUNBOOK_H31.md section 5; change only these four lines if your disks differ.
param([Parameter(Mandatory = $true)][string]$Step)
$ErrorActionPreference = "Stop"
$DATA = "C:\h31\data"
$WORK = "C:\h31\work"
$OUT = "C:\h31\out"
$WORKERS = 4
$KIT = Split-Path -Parent $MyInvocation.MyCommand.Path
$PY = Join-Path $KIT ".venv\Scripts\python.exe"
New-Item -ItemType Directory -Force $DATA, (Join-Path $WORK "logs"), $OUT | Out-Null
$LOG = Join-Path $WORK ("logs\" + $Step + ".txt")
switch ($Step) {
  "env"       { $a = @("$KIT\kit\env_capture.py", $WORK) }
  "smoke"     { $a = @("$KIT\kit\smoke_test.py", "$WORK\smoke") }
  "fetch"     { $a = @("$KIT\kit\fetch_data.py", $DATA) }
  "prepare"   { $a = @("$KIT\kit\prepare.py", $DATA, $WORK) }
  "pilot"     { $a = @("$KIT\kit\pilot_check.py", $DATA, $WORK, "$WORK\smoke", "--workers", "$WORKERS") }
  "select"    { $a = @("$KIT\kit\select_params.py", $WORK, "--workers", "$WORKERS") }
  "matrix"    { $a = @("$KIT\kit\run_matrix.py", $WORK, "--workers", "$WORKERS") }
  "metrics"   { $a = @("$KIT\kit\metrics.py", $WORK) }
  "selfcheck" { $a = @("$KIT\kit\self_check.py", $DATA, $WORK) }
  "package"   { $a = @("$KIT\kit\package_results.py", $DATA, $WORK, "$WORK\smoke", $OUT) }
  default     { Write-Output "unknown step $Step"; exit 2 }
}
$ErrorActionPreference = "Continue"
& $PY -I @a 2>&1 | ForEach-Object { $line = "$_"; Write-Output $line; Add-Content -Path $LOG -Value $line -Encoding UTF8 }
exit $LASTEXITCODE
