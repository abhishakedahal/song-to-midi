# AI Drum Transcriber Setup (Windows PowerShell)
param(
    [string]$PythonExe = "python"
)

$ErrorActionPreference = "Stop"
Write-Host "Creating virtual environment in .venv..."
& $PythonExe -m venv --system-site-packages .venv

Write-Host "Installing dependencies into .venv..."
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host "Building Max for Live device (.maxpat / .amxd)..."
.\.venv\Scripts\python.exe scripts/build_amxd.py

Write-Host "Setup complete. Start the local engine with: .\.venv\Scripts\python.exe -m engine.main serve"

