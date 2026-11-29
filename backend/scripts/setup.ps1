param([string]$Python = "py")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Python -eq "py") { & $Python -3.10 -m pip install -r requirements.txt } else { & $Python -m pip install -r requirements.txt }
if ($LASTEXITCODE -ne 0) { throw "Python paketleri kurulamadı." }
if (-not (Test-Path -LiteralPath ".env")) { Copy-Item -LiteralPath ".env.example" -Destination ".env" }
Write-Host "backend/.env dosyasındaki DATABASE_URL ve APP_SECRET alanlarını doldurun."
Write-Host "APP_SECRET üretmek için: py -3.10 -c 'import secrets; print(secrets.token_urlsafe(48))'"
