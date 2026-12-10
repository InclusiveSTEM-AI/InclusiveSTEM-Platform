# Start the API (development), Windows PowerShell.
Set-Location (Join-Path $PSScriptRoot "..\backend")
uvicorn main:app --reload --port 8000
