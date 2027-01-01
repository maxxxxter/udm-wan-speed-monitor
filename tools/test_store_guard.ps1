$ErrorActionPreference = 'Stop'
$identity = 'RadlerLabs.UDMWANSpeedMonitor'
$app = [pscustomobject]@{
    id = '9NK6ZGQM899R'
    packageIdentityName = $identity
    lastPublishedApplicationSubmission = @{ id = '123' }
    pendingApplicationSubmission = $null
}
& "$PSScriptRoot/store_guard.ps1" -Application $app -IdentityName $identity
function Assert-StoreBlocked([string] $reason) {
    try { & "$PSScriptRoot/store_guard.ps1" -Application $app -IdentityName $identity }
    catch { return }
    throw "Einreichung unzulaessig: $reason"
}
$app.pendingApplicationSubmission = @{ id = '456' }
Assert-StoreBlocked 'offener Entwurf'
$app.pendingApplicationSubmission = @{}
Assert-StoreBlocked 'unklarer Entwurf'
$app.pendingApplicationSubmission = $null
$app.id = 'anderesProdukt'
Assert-StoreBlocked 'Produkt-ID'
$app.id = '9NK6ZGQM899R'
$app.packageIdentityName = 'anderesPaket'
Assert-StoreBlocked 'Paketname'
$app.packageIdentityName = $identity
$app.lastPublishedApplicationSubmission = $null
Assert-StoreBlocked 'fehlende Vorversion'
$app.lastPublishedApplicationSubmission = @{ id = '123' }
$app.PSObject.Properties.Remove('pendingApplicationSubmission')
Assert-StoreBlocked 'Entwurfsstatus unbekannt'
'Store-Schutz OK (1 Freigabe, 6 Sperren)'
