$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

$ExePath = Join-Path $ScriptDir "target\release\aegis-audit.exe"
if (-not (Test-Path $ExePath)) {
    Write-Host "Compilation Release d'AegisAudit..." -ForegroundColor Cyan
    cargo build --release
}

$Port = 8787
$Url = "http://127.0.0.1:$Port"

Write-Host "Démarrage d'AegisAudit sur $Url ..." -ForegroundColor Green
$EdgeExe = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
if (-not (Test-Path $EdgeExe)) {
    $EdgeExe = "${env:ProgramFiles}\Microsoft\Edge\Application\msedge.exe"
}

Start-Job -ScriptBlock {
    param($u, $edge)
    Start-Sleep -Seconds 1
    if (Test-Path $edge) {
        Start-Process $edge "--app=$u"
    } else {
        Start-Process $u
    }
} -ArgumentList $Url, $EdgeExe | Out-Null

& $ExePath serve --port $Port
