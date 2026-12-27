# Store-Paket (MSIX) aus der fertigen EXE bauen. Unsigniert: Der Microsoft Store signiert beim Einreichen selbst.
# Die Werte fuer Identity und Herausgeber stehen nach der Namensreservierung im Partner Center unter
# Produktverwaltung > Produktidentitaet und werden als Umgebungsvariablen MSIX_IDENTITY_NAME, MSIX_PUBLISHER
# und MSIX_PUBLISHER_DISPLAY_NAME uebergeben (z. B. als GitHub-Variablen). Ohne sie entstehen Testwerte.
$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir
$localPython = Join-Path $scriptDir '.venv\Scripts\python.exe'
$python = if (Test-Path $localPython) { $localPython } else { 'python' }

$version = '2.0.10'
$exeName = "udm-wan-speed-monitor-$version.exe"
$exe = Join-Path $scriptDir "dist\$exeName"
if (-not (Test-Path $exe)) { throw "$exe fehlt, zuerst build_release.ps1 ausfuehren." }

$identity = if ($env:MSIX_IDENTITY_NAME) { $env:MSIX_IDENTITY_NAME } else { 'RadlerLabs.UDMWANSpeedMonitor' }
$publisher = if ($env:MSIX_PUBLISHER) { $env:MSIX_PUBLISHER } else { 'CN=Radler Labs Test' }
$publisherName = if ($env:MSIX_PUBLISHER_DISPLAY_NAME) { $env:MSIX_PUBLISHER_DISPLAY_NAME } else { 'Radler Labs' }

$stage = Join-Path $scriptDir 'build\msix'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
# Im Paket immer derselbe Dateiname, damit Startmenue und Autostart nach Store-Updates gueltig bleiben
Copy-Item $exe (Join-Path $stage 'udm-wan-speed-monitor.exe')
Copy-Item (Join-Path $scriptDir 'LICENSE') (Join-Path $stage 'LICENSE.txt')
Copy-Item (Join-Path $scriptDir 'THIRD_PARTY_NOTICES.md') (Join-Path $stage 'THIRD_PARTY_NOTICES.txt')
Copy-Item (Join-Path $scriptDir 'packaging\licenses') (Join-Path $stage 'licenses') -Recurse
& $python tools/msix_assets.py (Join-Path $stage 'Assets')
if ($LASTEXITCODE -ne 0) { throw 'Bilder fuer das Paket konnten nicht erzeugt werden.' }

$manifest = Get-Content (Join-Path $scriptDir 'packaging\msix\AppxManifest.xml') -Raw -Encoding UTF8
$manifest = $manifest.Replace('{IDENTITY_NAME}', $identity).Replace('{PUBLISHER}', [Security.SecurityElement]::Escape($publisher))
$manifest = $manifest.Replace('{PUBLISHER_DISPLAY_NAME}', [Security.SecurityElement]::Escape($publisherName))
$manifest = $manifest.Replace('{VERSION}', "$version.0").Replace('{EXE}', 'udm-wan-speed-monitor.exe')
[IO.File]::WriteAllText((Join-Path $stage 'AppxManifest.xml'), $manifest, (New-Object Text.UTF8Encoding $false))

# makeappx.exe aus dem neuesten installierten Windows SDK
$makeappx = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin' -Recurse -Filter makeappx.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match '\\x64\\' } | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeappx) { throw 'makeappx.exe nicht gefunden (Windows SDK fehlt).' }

$out = Join-Path $scriptDir "dist\UDM-WAN-Speed-Monitor-$version.msix"
& $makeappx.FullName pack /o /h SHA256 /d $stage /p $out
if ($LASTEXITCODE -ne 0) { throw "makeappx.exe ist mit Code $LASTEXITCODE fehlgeschlagen." }
& $python tools/store_screenshots.py (Join-Path $scriptDir 'dist\store-bilder')
if ($LASTEXITCODE -ne 0) { throw 'Store-Bilder konnten nicht erzeugt werden.' }
Write-Host "Store-Paket: $out"
