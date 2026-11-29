param([string]$Python = "py")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Python -eq "py") { & $Python -3.10 -m app.worker } else { & $Python -m app.worker }
