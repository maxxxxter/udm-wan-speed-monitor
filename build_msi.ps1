$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$installedWix = 'C:\Program Files (x86)\WiX Toolset v3.14\bin'
$portableWix = Join-Path $scriptDir '.tools\wix314'
$wixBin = if (Test-Path (Join-Path $installedWix 'candle.exe')) { $installedWix } else { $portableWix }
$candle = Join-Path $wixBin 'candle.exe'
$light = Join-Path $wixBin 'light.exe'
$obj = Join-Path $scriptDir 'installer\udm-wan-speed-monitor.wixobj'
$wxs = Join-Path $scriptDir 'installer\udm-wan-speed-monitor.wxs'
$out = Join-Path $scriptDir 'dist\UDM-WAN-Speed-Monitor-2.0.10.msi'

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
# Vor der Lizenz: Datenschutz-Hinweis (Bedingung der SignPath Foundation: vor der Installation zeigen)
$privacy = Get-Content (Join-Path $scriptDir 'PRIVACY.md') -Raw -Encoding UTF8
$text = $privacy + "`r`n`r`n" + ('-' * 60) + "`r`n`r`n" + (Get-Content (Join-Path $scriptDir 'LICENSE') -Raw)
$body = $text -replace '\\', '\\' -replace '\{', '\{' -replace '\}', '\}' -replace "`r?`n", "\par`r`n"
# Umlaute und Zeichen wie › als RTF-Unicode (\uN?), weil die Datei ASCII bleiben muss
$sb = New-Object Text.StringBuilder
foreach ($ch in $body.ToCharArray()) {
    $c = [int]$ch
    if ($c -gt 127) { $n = if ($c -gt 32767) { $c - 65536 } else { $c }; [void]$sb.Append("\u${n}?") } else { [void]$sb.Append($ch) }
}
$body = $sb.ToString()
Set-Content -Path $rtf -Value ("{\rtf1\ansi\deff0{\fonttbl{\f0 Consolas;}}\f0\fs16 " + $body + "}") -Encoding ASCII

& $candle -nologo -out $obj $wxs
if ($LASTEXITCODE -ne 0) {
    throw "WiX candle.exe failed with exit code $LASTEXITCODE."
}

& $light -nologo -sval -ext WixUIExtension -ext WixUtilExtension -cultures:de-de "-dWixUILicenseRtf=$rtf" -out $out $obj
if ($LASTEXITCODE -ne 0) {
    throw "WiX light.exe failed with exit code $LASTEXITCODE."
}
