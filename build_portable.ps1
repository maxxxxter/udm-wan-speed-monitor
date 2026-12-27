# Portable Ausgabe: dieselbe EXE plus portable.flag. Einstellungen und Verlauf landen dann im Unterordner "Daten" neben der EXE.
$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$dist = Join-Path $scriptDir 'dist'
$exe = Join-Path $dist 'udm-wan-speed-monitor-2.0.10.exe'
if (-not (Test-Path $exe)) { throw 'Erst build_release.ps1 ausführen.' }

$stage = Join-Path $dist 'portable\UDM WAN Speed Monitor'
Remove-Item -Recurse -Force (Join-Path $dist 'portable') -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item $exe $stage
Set-Content -Path (Join-Path $stage 'portable.flag') -Value 'Diese Datei schaltet den portablen Modus ein. Daten liegen im Ordner "Daten" neben der EXE.' -Encoding UTF8
Copy-Item (Join-Path $scriptDir 'LICENSE') (Join-Path $stage 'LICENSE.txt')
$readme = @"
UDM WAN Speed Monitor 2.0.10 (portabel)

Starten: udm-wan-speed-monitor-2.0.10.exe doppelklicken.
Es wird nichts installiert. Einstellungen und Verlauf liegen im Ordner "Daten" neben der EXE,
der Ordner lässt sich also auf einen USB-Stick kopieren. Zum Entfernen den Ordner löschen.

Portable mode: settings and history are stored in the "Daten" folder next to the EXE.
Nothing is installed; delete the folder to remove the app.

Lizenz / License: GPL-3.0-or-later, siehe LICENSE.txt
https://radler-labs.de
"@
Set-Content -Path (Join-Path $stage 'LIESMICH.txt') -Value $readme -Encoding UTF8

$zip = Join-Path $dist 'udm-wan-speed-monitor-2.0.10-portable.zip'
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $stage -DestinationPath $zip
Write-Host "Portable: $zip"
