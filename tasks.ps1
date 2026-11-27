# Windows stand-in for the Makefile:  .\tasks.ps1 dev | test | seed | replay | train | capture-report | install
param([Parameter(Mandatory = $true)][string]$Target)
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Set-Location $PSScriptRoot
switch ($Target) {
    "install"        { python -m venv .venv; & $py -m pip install -r requirements.txt }
    "dev"            { & $py -m uvicorn app.main:app --reload --port 8000 }
    "test"           { & $py -m pytest -q }
    "seed"           { & $py scripts/seed_from_csv.py }
    "replay"         { & $py scripts/replay_eval.py }
    "train"          { & $py scripts/train_model.py }
    "capture-report" { & $py scripts/capture_report.py }
    default          { Write-Error "Unknown target: $Target" }
}
