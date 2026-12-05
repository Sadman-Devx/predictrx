<#
  Copies every file in .\payload into your PredictRx project. New files are added, existing files are replaced.
  Every file it replaces is first copied to a backup folder NEXT TO the project (outside the repo).
  It does not run git, tests, migrations or anything else.

  Usage (from the project root, the folder that contains "backend"):
      powershell -ExecutionPolicy Bypass -File .\predictrx-backend-update\apply.ps1
  Or name the project:
      powershell -ExecutionPolicy Bypass -File .\apply.ps1 -Project C:\path\to\predictrx
  Preview only (changes nothing):
      ... -DryRun
#>
param(
    [string]$Project = (Get-Location).Path,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"

$Project = (Resolve-Path $Project).Path
$payload = (Resolve-Path (Join-Path $PSScriptRoot "payload")).Path

if (-not (Test-Path (Join-Path $Project "backend\manage.py"))) {
    throw "backend\manage.py not found in '$Project'. Run this from the project root, or pass -Project <root folder>."
}

$stamp  = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = Join-Path (Split-Path $Project -Parent) ("predictrx-backup-before-update-" + $stamp)
$new = 0; $replaced = 0

Get-ChildItem -Path $payload -Recurse -File -Force | ForEach-Object {
    $rel  = $_.FullName.Substring($payload.Length).TrimStart('\', '/')
    $dest = Join-Path $Project $rel

    if (Test-Path $dest) {
        $replaced++
        Write-Host ("REPLACE  " + $rel)
        if (-not $DryRun) {
            $bak = Join-Path $backup $rel
            New-Item -ItemType Directory -Force -Path (Split-Path $bak -Parent) | Out-Null
            Copy-Item -LiteralPath $dest -Destination $bak -Force
        }
    } else {
        $new++
        Write-Host ("NEW      " + $rel)
    }

    if (-not $DryRun) {
        New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
    }
}

Write-Host ""
if ($DryRun) {
    Write-Host "DRY RUN: nothing was changed. $new new, $replaced would be replaced."
} else {
    Write-Host "Done. $new new, $replaced replaced."
    if ($replaced -gt 0) { Write-Host "Backup of replaced files: $backup" }
    Write-Host ""
    Write-Host "Next, by hand (this script ran none of it):"
    Write-Host "  cd backend"
    Write-Host "  python manage.py check"
    Write-Host "  python manage.py makemigrations --check --dry-run"
    Write-Host "  pytest -q"
}
