$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$installedWix = 'C:\Program Files (x86)\WiX Toolset v3.14\bin'
$portableWix = Join-Path $scriptDir '.tools\wix314'
$wixBin = if (Test-Path (Join-Path $installedWix 'candle.exe')) { $installedWix } else { $portableWix }
$candle = Join-Path $wixBin 'candle.exe'
$light = Join-Path $wixBin 'light.exe'
$obj = Join-Path $scriptDir 'installer\udm-wan-speed-monitor.wixobj'
$wxs = Join-Path $scriptDir 'installer\udm-wan-speed-monitor.wxs'
$out = Join-Path $scriptDir 'dist\UDM-WAN-Speed-Monitor-2.0.6.msi'

if (-not (Test-Path $candle) -or -not (Test-Path $light)) {
    # WiX 3.14 bei Bedarf als portable Binaries holen (offizielles Release des WiX-Projekts)
    $zip = Join-Path $env:TEMP 'wix314-binaries.zip'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip' -OutFile $zip
    New-Item -ItemType Directory -Force -Path $portableWix | Out-Null
    Expand-Archive -Path $zip -DestinationPath $portableWix -Force
    $wixBin = $portableWix
    $candle = Join-Path $wixBin 'candle.exe'
    $light = Join-Path $wixBin 'light.exe'
}

# Lizenztext fuer den Installer-Dialog (RTF aus LICENSE erzeugen)
$rtf = Join-Path $scriptDir 'installer\license.rtf'
$body = (Get-Content (Join-Path $scriptDir 'LICENSE') -Raw) -replace '\\', '\\' -replace '\{', '\{' -replace '\}', '\}' -replace "`r?`n", "\par`r`n"
Set-Content -Path $rtf -Value ("{\rtf1\ansi\deff0{\fonttbl{\f0 Consolas;}}\f0\fs16 " + $body + "}") -Encoding ASCII

& $candle -nologo -out $obj $wxs
if ($LASTEXITCODE -ne 0) {
    throw "WiX candle.exe failed with exit code $LASTEXITCODE."
}

& $light -nologo -sval -ext WixUIExtension -ext WixUtilExtension -cultures:de-de "-dWixUILicenseRtf=$rtf" -out $out $obj
if ($LASTEXITCODE -ne 0) {
    throw "WiX light.exe failed with exit code $LASTEXITCODE."
}
