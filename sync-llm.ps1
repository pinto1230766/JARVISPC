<#
.SYNOPSIS
    Synchronise les modeles LLM locaux entre LM Studio (E:\MODELS_LLM) et Ollama (E:\MODELS_OLLAMA)
    sans dupliquer l'espace disque (HardLinks NTFS sur le meme volume E:\).

.PARAMETER Direction
    Both (defaut), OllamaToLMStudio, ou LMStudioToOllama

.PARAMETER Filter
    Filtre optionnel (regex/sous-chaine) sur le nom du fichier GGUF pour tester un modele precis.

.PARAMETER DryRun
    Simule les operations sans rien modifier sur le disque.
#>
param(
    [ValidateSet("Both", "OllamaToLMStudio", "LMStudioToOllama")]
    [string]$Direction = "Both",
    [string]$Filter = "",
    [switch]$DryRun,
    [string]$LMStudioDir = "E:\MODELS_LLM",
    [string]$OllamaDir = $env:OLLAMA_MODELS
)

$ErrorActionPreference = "Stop"

if (-not $OllamaDir) {
    $OllamaDir = "E:\MODELS_OLLAMA"
}

Write-Host "=== Synchronisation LM Studio <-> Ollama (HardLinks NTFS, 0 Go duplique) ===" -ForegroundColor Cyan
Write-Host "LM Studio : $LMStudioDir"
Write-Host "Ollama    : $OllamaDir"
Write-Host "Direction : $Direction | DryRun : $DryRun"
Write-Host ""

function Assert-SameNtfsVolume {
    param(
        [string]$PathA,
        [string]$PathB
    )
    $fullA = [System.IO.Path]::GetFullPath($PathA)
    $fullB = [System.IO.Path]::GetFullPath($PathB)
    $rootA = [System.IO.Path]::GetPathRoot($fullA)
    $rootB = [System.IO.Path]::GetPathRoot($fullB)

    if (-not $rootA -or -not $rootB) {
        throw "Impossible de determiner la racine de volume pour '$fullA' ou '$fullB'."
    }
    if ($rootA.TrimEnd('\').ToUpperInvariant() -ne $rootB.TrimEnd('\').ToUpperInvariant()) {
        throw "LMStudioDir ('$fullA', volume $rootA) et OllamaDir ('$fullB', volume $rootB) doivent etre sur le MEME volume NTFS pour les HardLinks."
    }
    $driveInfo = New-Object System.IO.DriveInfo($rootA)
    if (-not $driveInfo.IsReady) {
        throw "Le volume '$rootA' n'est pas pret."
    }
    if ($driveInfo.DriveFormat -ne "NTFS") {
        throw "Le volume '$rootA' est formate en '$($driveInfo.DriveFormat)'. NTFS est requis pour les HardLinks."
    }
    return $rootA
}

function Get-VolumeRelativePath {
    param(
        [string]$FullPath,
        [string]$VolumeRoot
    )
    $normFull = [System.IO.Path]::GetFullPath($FullPath)
    $normRoot = $VolumeRoot.TrimEnd('\') + '\'
    if ($normFull.StartsWith($normRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        return "\" + $normFull.Substring($normRoot.Length)
    }
    return $normFull
}

$volumeRoot = Assert-SameNtfsVolume -PathA $LMStudioDir -PathB $OllamaDir

function Test-IsGgufFile {
    param([string]$FilePath)
    if (-not (Test-Path $FilePath)) { return $false }
    $stream = [System.IO.File]::OpenRead($FilePath)
    try {
        $buf = New-Object byte[] 4
        $read = $stream.Read($buf, 0, 4)
        if ($read -lt 4) { return $false }
        return ($buf[0] -eq 0x47 -and $buf[1] -eq 0x47 -and $buf[2] -eq 0x55 -and $buf[3] -eq 0x46) # "GGUF"
    } finally {
        $stream.Close()
    }
}

function Get-SafeOllamaName {
    param([string]$RawName)
    $base = $RawName -replace '(?i)\.gguf$', ''
    # Normalise en minuscules et remplace caracteres non autorises par '-'
    $safe = $base.ToLower() -replace '[^a-z0-9._-]', '-'
    $safe = $safe -replace '-+', '-'
    $safe = $safe.Trim('-.')
    return $safe
}

function Ensure-HardLink {
    param(
        [string]$LinkPath,
        [string]$TargetPath
    )
    if (Test-Path $LinkPath) {
        return "exists"
    }
    $parent = Split-Path -Parent $LinkPath
    if (-not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    New-Item -ItemType HardLink -Path $LinkPath -Target $TargetPath | Out-Null
    return "created"
}

# ==============================================================================
# 1. OLLAMA -> LM STUDIO
# ==============================================================================
if ($Direction -eq "Both" -or $Direction -eq "OllamaToLMStudio") {
    Write-Host "--- [1/2] Ollama -> LM Studio ---" -ForegroundColor Yellow
    $manifestsRoot = Join-Path $OllamaDir "manifests"
    $blobsRoot = Join-Path $OllamaDir "blobs"

    if (Test-Path $manifestsRoot) {
        $relLMRoot = Get-VolumeRelativePath -FullPath $LMStudioDir -VolumeRoot $volumeRoot
        $manifestFiles = Get-ChildItem -Path $manifestsRoot -File -Recurse
        foreach ($mf in $manifestFiles) {
            try {
                $json = Get-Content -Path $mf.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                Write-Warning "Manifest illisible : $($mf.FullName)"
                continue
            }

            $modelLayer = $json.layers | Where-Object { $_.mediaType -eq "application/vnd.ollama.image.model" } | Select-Object -First 1
            if (-not $modelLayer) { continue }

            $blobName = $modelLayer.digest -replace ':', '-'
            $blobPath = Join-Path $blobsRoot $blobName
            if (-not (Test-Path $blobPath)) {
                Write-Warning "Blob introuvable : $blobPath"
                continue
            }

            if (-not (Test-IsGgufFile $blobPath)) {
                Write-Host "  [IGNORE] Pas un GGUF : $($mf.FullName)" -ForegroundColor DarkGray
                continue
            }

            $tag = $mf.Name
            $modelName = Split-Path -Leaf (Split-Path -Parent $mf.FullName)
            $lmFolderName = "$modelName-$tag" -replace '[^a-zA-Z0-9._-]', '-'
            if ($Filter -and $lmFolderName -notmatch $Filter) { continue }

            $lmDestDir = Join-Path (Join-Path $LMStudioDir "ollama") $lmFolderName
            $lmDestFile = Join-Path $lmDestDir "$lmFolderName.gguf"

            # Verifier si ce blob est deja un hardlink vers un fichier existant dans LM Studio (eviter les doublons visuels)
            $existingLinks = fsutil hardlink list $blobPath 2>$null
            $alreadyInLMStudio = $false
            if ($existingLinks) {
                foreach ($lnk in $existingLinks) {
                    if ($lnk -like "$relLMRoot*") {
                        $alreadyInLMStudio = $true
                        break
                    }
                }
            }

            if ($alreadyInLMStudio) {
                Write-Host "  [DEJA LIE] $modelName`:$tag est deja lie a un GGUF dans LM Studio" -ForegroundColor DarkGray
                continue
            }

            if ($DryRun) {
                Write-Host "  [DRY-RUN] HardLink $lmDestFile -> $blobPath" -ForegroundColor Cyan
            } else {
                $res = Ensure-HardLink -LinkPath $lmDestFile -TargetPath $blobPath
                Write-Host "  [OK:$res] $modelName`:$tag -> $lmDestFile" -ForegroundColor Green
            }
        }
    } else {
        Write-Warning "Dossier manifests introuvable : $manifestsRoot"
    }
    Write-Host ""
}

# ==============================================================================
# 2. LM STUDIO -> OLLAMA
# ==============================================================================
if ($Direction -eq "Both" -or $Direction -eq "LMStudioToOllama") {
    Write-Host "--- [2/2] LM Studio -> Ollama ---" -ForegroundColor Yellow
    if (-not (Test-Path $LMStudioDir)) {
        Write-Warning "Dossier LM Studio introuvable : $LMStudioDir"
    } else {
        $blobsRoot = Join-Path $OllamaDir "blobs"
        if (-not (Test-Path $blobsRoot) -and -not $DryRun) {
            New-Item -ItemType Directory -Path $blobsRoot -Force | Out-Null
        }

        # Recuperer les modeles deja presents dans Ollama
        $existingOllamaModels = @{}
        $ollamaListOut = ollama list 2>$null
        if ($ollamaListOut) {
            foreach ($line in ($ollamaListOut | Select-Object -Skip 1)) {
                if ($line -match '^(\S+)') {
                    $mName = $Matches[1]
                    $existingOllamaModels[$mName] = $true
                    $existingOllamaModels[($mName -replace ':latest$', '')] = $true
                }
            }
        }

        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        $ggufFiles = Get-ChildItem -Path $LMStudioDir -Filter "*.gguf" -Recurse -File
        foreach ($f in $ggufFiles) {
            # Ignorer les liens qui viennent deja du dossier ollama/
            if ($f.FullName -like "$LMStudioDir\ollama\*") { continue }

            # Ignorer les projecteurs vision mmproj
            if ($f.Name -match '(?i)mmproj') {
                Write-Host "  [IGNORE mmproj] $($f.Name)" -ForegroundColor DarkGray
                continue
            }

            # Ignorer les GGUF decoupes en plusieurs parties (00001-of-00003, etc.)
            if ($f.Name -match '-\d{5}-of-\d{5}\.gguf$') {
                Write-Host "  [IGNORE split GGUF] $($f.Name) (multi-fichiers non supporte directement)" -ForegroundColor DarkYellow
                continue
            }

            if ($Filter -and $f.FullName -notmatch $Filter) { continue }

            # Si le nom du fichier est generique (ex: model.gguf), utiliser le nom du dossier parent
            $baseLabel = [System.IO.Path]::GetFileNameWithoutExtension($f.Name)
            if ($baseLabel -match '^(?i)(model|ggml-model)$') {
                $baseLabel = Split-Path -Leaf $f.DirectoryName
            }
            $ollamaModelName = Get-SafeOllamaName $baseLabel

            if ($existingOllamaModels.ContainsKey($ollamaModelName)) {
                Write-Host "  [DEJA DANS OLLAMA] $ollamaModelName ($($f.Name))" -ForegroundColor DarkGray
                continue
            }

            $sizeGB = [math]::Round($f.Length / 1GB, 2)
            if ($DryRun) {
                Write-Host "  [DRY-RUN] Importerait $ollamaModelName ($sizeGB Go) depuis $($f.FullName)" -ForegroundColor Cyan
                continue
            }

            Write-Host "  [IMPORT] $ollamaModelName ($sizeGB Go)..." -ForegroundColor White
            Write-Host "    1. Calcul SHA-256..." -ForegroundColor DarkGray
            $hashObj = Get-FileHash -Path $f.FullName -Algorithm SHA256
            $sha256 = $hashObj.Hash.ToLower()
            $blobPath = Join-Path $blobsRoot "sha256-$sha256"

            Write-Host "    2. Pre-creation HardLink blob : sha256-$($sha256.Substring(0,12))..." -ForegroundColor DarkGray
            $linkRes = Ensure-HardLink -LinkPath $blobPath -TargetPath $f.FullName

            # Creer un Modelfile temporaire unique en UTF-8 sans BOM avec echappement des guillemets
            $tmpModelfile = Join-Path $env:TEMP ("Modelfile-" + $ollamaModelName + "-" + [Guid]::NewGuid().ToString("N") + ".tmp")
            $escapedSourcePath = $f.FullName.Replace('"', '\"')
            [System.IO.File]::WriteAllText($tmpModelfile, "FROM `"$escapedSourcePath`"`n", $utf8NoBom)

            try {
                Write-Host "    3. Enregistrement dans Ollama (ollama create $ollamaModelName)..." -ForegroundColor DarkGray
                $prevEAP = $ErrorActionPreference
                $ErrorActionPreference = "Continue"
                $createOut = & ollama create $ollamaModelName -f $tmpModelfile 2>&1
                $exitCode = $LASTEXITCODE
                $ErrorActionPreference = $prevEAP
                if ($exitCode -ne 0) {
                    Write-Warning "    [ECHEC] ollama create $ollamaModelName : $createOut"
                    # Nettoyer le hardlink seulement si on vient de le creer et qu'il a echoue
                    if ($linkRes -eq "created" -and (Test-Path $blobPath)) {
                        $existingOnFail = fsutil hardlink list $blobPath 2>$null
                        if ($existingOnFail -and $existingOnFail.Count -ge 2) {
                            Remove-Item -Path $blobPath -Force -ErrorAction SilentlyContinue
                        }
                    }
                } else {
                    if (-not (Test-Path $blobPath)) {
                        Write-Warning "    [WARN] Blob attendu introuvable apres create : $blobPath"
                        continue
                    }

                    # Verifier que le blob est toujours un hardlink vers le fichier source (0 duplication)
                    $relSource = Get-VolumeRelativePath -FullPath $f.FullName -VolumeRoot $volumeRoot
                    $linksAfter = fsutil hardlink list $blobPath 2>$null
                    $linkedToSource = $false
                    if ($linksAfter) {
                        foreach ($lnk in $linksAfter) {
                            if ($lnk.Trim().Equals($relSource, [System.StringComparison]::OrdinalIgnoreCase)) {
                                $linkedToSource = $true
                                break
                            }
                        }
                    }

                    if ($linkedToSource -and $linksAfter.Count -ge 2) {
                        Write-Host "    [OK - 0 Go duplique] $ollamaModelName pret dans Ollama !" -ForegroundColor Green
                    } else {
                        # Verifier le SHA-256 du blob avant tout remplacement securise
                        $blobHash = (Get-FileHash -Path $blobPath -Algorithm SHA256).Hash.ToLower()
                        if ($blobHash -ne $sha256) {
                            Write-Warning "    [SECURITE] SHA-256 du blob ($blobHash) != source ($sha256). Remplacement annule."
                            continue
                        }

                        Write-Host "    [DEDUP] Remplacement atomique de la copie par un HardLink NTFS..." -ForegroundColor Yellow
                        $tmpLink = Join-Path $blobsRoot ("tmp-hl-" + [Guid]::NewGuid().ToString("N"))
                        $bakBlob = "$blobPath.bak-" + [Guid]::NewGuid().ToString("N")
                        try {
                            New-Item -ItemType HardLink -Path $tmpLink -Target $f.FullName | Out-Null
                            Move-Item -Path $blobPath -Destination $bakBlob -Force
                            Move-Item -Path $tmpLink -Destination $blobPath -Force
                            if (Test-Path $blobPath) {
                                Remove-Item -Path $bakBlob -Force -ErrorAction SilentlyContinue
                                Write-Host "    [OK - deduplique] $ollamaModelName pret dans Ollama !" -ForegroundColor Green
                            } else {
                                throw "Le blob deduplique n'est pas apparu a destination."
                            }
                        } catch {
                            Write-Warning "    [ROLLBACK] Echec deduplication securisee : $($_.Exception.Message)"
                            if ((-not (Test-Path $blobPath)) -and (Test-Path $bakBlob)) {
                                Move-Item -Path $bakBlob -Destination $blobPath -Force -ErrorAction SilentlyContinue
                            }
                            if (Test-Path $tmpLink) {
                                Remove-Item -Path $tmpLink -Force -ErrorAction SilentlyContinue
                            }
                        }
                    }
                }
            } finally {
                Remove-Item -Path $tmpModelfile -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

Write-Host ""
Write-Host "=== Termine ===" -ForegroundColor Cyan
