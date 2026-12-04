<#
.SYNOPSIS
    Assistant rapide et securise pour connecter Jarvis a votre Home Assistant.
    Ouvre la page Securite de Home Assistant, sauvegarde config.json.bak, restreint les ACL NTFS,
    enregistre votre jeton localement dans config.json et teste la connexion.
#>
$ErrorActionPreference = "Stop"
$cfgPath = "E:\JARVISPC\config.json"
$backupPath = "$cfgPath.bak"

if (-not (Test-Path -LiteralPath $cfgPath)) {
    Write-Error "Fichier introuvable : $cfgPath"
    exit 1
}

$cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
$haUrl = $cfg.home_assistant.url
if (-not $haUrl) { $haUrl = "http://192.168.1.111:8123" }

Write-Host "=== Connexion Home Assistant <-> Jarvis ===" -ForegroundColor Cyan
Write-Host "Home Assistant detecte : $haUrl" -ForegroundColor Green

if ($haUrl -match '^http://') {
    Write-Warning "URL Home Assistant non chiffree (HTTP) : $haUrl. Votre jeton transite en clair sur le reseau ; privilegiez HTTPS si possible."
}

Write-Host "Ouverture de votre page Profil > Securite dans le navigateur..."
Start-Process "$haUrl/profile/security"
Write-Host ""
Write-Host "1. Descendez tout en bas : 'Jetons d'acces de longue duree'"
Write-Host "2. Cliquez sur 'Creer un jeton' (nom : Jarvis) et copiez-le."
Write-Host ""

$secureToken = Read-Host "Collez votre jeton Home Assistant ici puis Entree" -AsSecureString
$bstr = [IntPtr]::Zero
$token = ""
try {
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
    $raw = [System.Runtime.InteropServices.Marshal]::PtrToStringUni($bstr)
    if ($raw) { $token = $raw.Trim() }
} finally {
    if ($bstr -ne [IntPtr]::Zero) {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

if (-not $token) {
    Write-Warning "Aucun jeton saisi. Annule."
    exit 1
}

# Sauvegarde config.json.bak avant ecriture
Copy-Item -LiteralPath $cfgPath -Destination $backupPath -Force
Write-Host "Sauvegarde creee : $backupPath" -ForegroundColor DarkGray

# Enregistrer dans config.json (UTF-8 sans BOM)
if (-not $cfg.home_assistant) {
    $cfg | Add-Member -NotePropertyName "home_assistant" -NotePropertyValue ([PSCustomObject]@{ url = $haUrl; token = "" })
}
$cfg.home_assistant.token = $token
[System.IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json -Depth 10) + "`n", (New-Object System.Text.UTF8Encoding($false)))

# Restreindre les ACL NTFS de config.json (et config.json.bak) a l'utilisateur courant + SYSTEM
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$userSid = "*$($identity.User.Value)"
$systemSid = "*S-1-5-18"
foreach ($targetFile in @($cfgPath, $backupPath)) {
    if (Test-Path -LiteralPath $targetFile) {
        & icacls $targetFile /inheritance:r /grant:r "${userSid}:(F)" "${systemSid}:(F)" | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Echec de restriction des ACL NTFS sur $targetFile (code $LASTEXITCODE)."
        }
    }
}
Write-Host "Permissions NTFS restreintes a $($identity.Name) + SYSTEM sur config.json." -ForegroundColor Green

# Test reel de connexion
Write-Host "Test de connexion a $haUrl/api/states ..." -ForegroundColor Yellow
try {
    $headers = @{ Authorization = "Bearer $token" }
    $states = Invoke-RestMethod -Uri "$haUrl/api/states" -Headers $headers -TimeoutSec 8
    Write-Host "[OK] Connecte ! $($states.Count) entites Home Assistant detectees pour Jarvis." -ForegroundColor Green
    $states | Select-Object -First 8 entity_id, state | Format-Table -AutoSize
} catch {
    Write-Warning "Echec du test : $_"
    exit 1
}
