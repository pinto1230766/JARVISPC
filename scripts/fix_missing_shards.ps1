<#
.SYNOPSIS
    Diagnostique et repare les shards GGUF manquants pour Qwen4-35B-A3B-Uncensored et DeepSeek-V4.1-Flash.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File E:\JARVISPC\scripts\fix_missing_shards.ps1 -Status
    powershell -ExecutionPolicy Bypass -File E:\JARVISPC\scripts\fix_missing_shards.ps1 -RepairQwen4
    powershell -ExecutionPolicy Bypass -File E:\JARVISPC\scripts\fix_missing_shards.ps1 -RepairDeepSeekEngram
#>
param(
    [switch]$Status,
    [switch]$RepairQwen4,
    [switch]$RepairDeepSeekEngram
)

$ErrorActionPreference = "Stop"

$qwen4Dir = "E:\MODELS_LLM\Abiray\Qwen4-35B-A3B-GSQ-RCO-Uncensored-abliterated-GGUF"
$qwen4Shard1 = Join-Path $qwen4Dir "Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_S-00001-of-00002.gguf"
$qwen4Shard2 = Join-Path $qwen4Dir "Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_S-00002-of-00002.gguf"
$qwen4Ngram  = Join-Path $qwen4Dir "Qwen4-35B-A3B-ngram-Q8_0.gguf"
$qwen4Url    = "https://huggingface.co/Abiray/Qwen4-35B-A3B-GSQ-RCO-Uncensored-abliterated-GGUF/resolve/main/Qwen4-35B-A3B-Uncensored-GSQ-RCO-IQ3_S-00001-of-00002.gguf"

$dsDir    = "E:\MODELS_LLM\Abiray\DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-Coder-GGUF"
$dsEngram = Join-Path $dsDir "DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf"
$dsShard6 = Join-Path $dsDir "DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-Coder-IQ2_XXS-00006-of-00006.gguf"
$dsUrl    = "https://huggingface.co/Abiray/DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-Coder-GGUF/resolve/main/DeepSeek-V4.1-Flash-Engram-IQ4_NL.gguf"

$kitkatDir = "E:\MODELS_LLM\0xKitkat\Qwen3.8-Flash-Next-125B-UltraLite-37GiB-GGUF"

function Show-Status {
    $drive = Get-PSDrive -Name E -ErrorAction SilentlyContinue
    if ($drive) {
        $freeGb = [math]::Round($drive.Free / 1GB, 1)
        Write-Host "=== Espace libre sur E:\ : $freeGb Go ===" -ForegroundColor Cyan
    }

    Write-Host "`n[1] Qwen4-35B-A3B-GSQ-RCO-Uncensored (RECOMMANDE : 16.14 GiB a telecharger, 100% VRAM 24 Go)" -ForegroundColor Green
    Write-Host "    Dossier : $qwen4Dir"
    Write-Host "    Shard 1 (IQ3_S 16.14 GiB) : $(if (Test-Path $qwen4Shard1) { 'PRESENT' } else { 'MANQUANT -> lancer -RepairQwen4' })"
    Write-Host "    Ngram   (Q8_0  20.27 GiB) : $(if (Test-Path $qwen4Ngram)  { 'PRESENT' } else { 'MANQUANT' })"
    Write-Host "    Hardlink Shard 2          : $(if (Test-Path $qwen4Shard2) { 'PRESENT' } else { 'A CREER' })"

    Write-Host "`n[2] DeepSeek-V4.1-Flash-1017-Uncensored-GSQ-RCO-Coder (ATTENTION : 103 GiB a telecharger, lent sur 32 Go RAM)" -ForegroundColor Yellow
    Write-Host "    Dossier : $dsDir"
    $dsParts = (Get-ChildItem $dsDir -Filter "*-of-00006.gguf" -ErrorAction SilentlyContinue).Count
    Write-Host "    Shards backbone presents  : $dsParts / 6"
    Write-Host "    Engram (IQ4_NL 103 GiB)   : $(if (Test-Path $dsEngram) { 'PRESENT' } else { 'MANQUANT -> lancer -RepairDeepSeekEngram' })"
    Write-Host "    Hardlink Shard 6          : $(if (Test-Path $dsShard6) { 'PRESENT' } else { 'A CREER' })"
    Write-Host "    Note Strata               : Strata >= 0.2.13 ne supporte plus DeepSeek (utiliser llama-server.exe b12613)."

    Write-Host "`n[3] 0xKitkat Qwen3.8-Flash-Next-125B-UltraLite-37GiB" -ForegroundColor Magenta
    Write-Host "    Dossier : $kitkatDir"
    $kkParts = (Get-ChildItem $kitkatDir -Filter "*.gguf" -ErrorAction SilentlyContinue).Count
    Write-Host "    Shards presents : $kkParts / 3 (exige un fork llama.cpp recompile avec patches/qwen4exp-under40.patch)"
}

if (-not $RepairQwen4 -and -not $RepairDeepSeekEngram) {
    Show-Status
    exit 0
}

if ($RepairQwen4) {
    if (-not (Test-Path $qwen4Ngram)) {
        Write-Error "Fichier ngram introuvable : $qwen4Ngram"
        exit 1
    }
    Write-Host "[Qwen4] Telechargement du Shard 1 (16.14 GiB, reprise auto)..." -ForegroundColor Cyan
    & curl.exe -L -C - --fail --progress-bar -o $qwen4Shard1 $qwen4Url
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if (-not (Test-Path $qwen4Shard2)) {
        Write-Host "[Qwen4] Creation du hardlink Shard 2 -> Qwen4-35B-A3B-ngram-Q8_0.gguf (0 Go duplique)..." -ForegroundColor Green
        New-Item -ItemType HardLink -Path $qwen4Shard2 -Target $qwen4Ngram | Out-Null
    }
    Write-Host "[OK] Qwen4-35B-A3B-Uncensored est pret pour LM Studio et llama-server !" -ForegroundColor Green
}

if ($RepairDeepSeekEngram) {
    Write-Host "[ATTENTION] Le fichier Engram pese 103 GiB et, avec 32 Go de RAM, les 67 GiB d'experts pagineront sur SSD (~1-3 t/s)." -ForegroundColor Yellow
    $ans = Read-Host "Taper OUI pour confirmer le telechargement de 103 GiB"
    if ($ans -ne "OUI") {
        Write-Host "Annule." -ForegroundColor Gray
        exit 0
    }
    & curl.exe -L -C - --fail --progress-bar -o $dsEngram $dsUrl
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if (-not (Test-Path $dsShard6)) {
        New-Item -ItemType HardLink -Path $dsShard6 -Target $dsEngram | Out-Null
    }
    Write-Host "[OK] DeepSeek-V4.1-Flash Shard 6 lie. Lancez via E:\MODELS_LLM\tools\llama.cpp\llama-server.exe." -ForegroundColor Green
}
