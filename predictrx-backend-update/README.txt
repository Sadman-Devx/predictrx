PredictRx backend update (roadmap #13, #11, #12, #1, #4, #6)

1. Unzip this folder anywhere.
2. Open PowerShell in your project root (the folder that contains "backend").
3. Preview:   powershell -ExecutionPolicy Bypass -File <path-to>\predictrx-backend-update\apply.ps1 -DryRun
4. Apply:     powershell -ExecutionPolicy Bypass -File <path-to>\predictrx-backend-update\apply.ps1

Replaced files are backed up first, in a folder next to the project. Nothing is committed or pushed.
Read backend-pr-note.md for what changed and what to check.
BEFORE running "python manage.py migrate" on real data: check for duplicate emails (see the PR note, Migrations).
