# msstore apps get (v0.4.5) gibt auch leere Felder explizit als null aus.
param(
    [Parameter(Mandatory)] [pscustomobject] $Application,
    [Parameter(Mandatory)] [string] $IdentityName
)
$ErrorActionPreference = 'Stop'
if ($Application.id -cne '9NK6ZGQM899R' -or $Application.packageIdentityName -cne $IdentityName) {
    throw 'Store-Produkt und Paket passen nicht zusammen.'
}
if (-not $Application.lastPublishedApplicationSubmission.id) {
    throw 'Die letzte Veroeffentlichung konnte nicht ermittelt werden.'
}
if ($Application.PSObject.Properties.Name -notcontains 'pendingApplicationSubmission') {
    throw 'Entwurfsstatus fehlt. Keine Einreichung.'
}
if ($null -ne $Application.pendingApplicationSubmission) {
    throw 'Offene Einreichung im Partner Center. Zuerst dort pruefen. Kein Entwurf wird ersetzt.'
}
