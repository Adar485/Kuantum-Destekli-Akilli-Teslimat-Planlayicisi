param([string]$Python = "py", [int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Python -eq "py") { & $Python -3.10 -m uvicorn app.main:app --host 127.0.0.1 --port $Port } else { & $Python -m uvicorn app.main:app --host 127.0.0.1 --port $Port }
