<#
.SYNOPSIS
    Active le demarrage automatique complet de Jarvis a l'ouverture de session Windows
    (Ollama :11434 + Backend Jarvis :4700 + Daemon Vocal + Open WebUI :8080 en arriere-plan,
    avec option -EnableTailscale pour activer Tailscale Serve HTTPS).
#>
param(
    [switch]$Uninstall,
    [switch]$EnableTailscale
)

$ErrorActionPreference = "Stop"

$projectRoot = "E:\JARVISPC"
$logsDir = Join-Path $projectRoot "logs"
$startupDir = [Environment]::GetFolderPath("Startup")
if (-not $startupDir -and $env:APPDATA) {
    $startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
}
if (-not $startupDir) {
    throw "Impossible de determiner le dossier Startup Windows."
}
$shortcutPath = Join-Path $startupDir "JarvisLocal.lnk"
$launcherPath = Join-Path $projectRoot "start-jarvis-autostart.ps1"

if ($Uninstall) {
    $removed = $false
    if (Test-Path $shortcutPath) {
        Remove-Item $shortcutPath -Force
        Write-Host "[OK] Raccourci supprime : $shortcutPath" -ForegroundColor Yellow
        $removed = $true
    }
    if (Test-Path $launcherPath) {
        Remove-Item $launcherPath -Force
        Write-Host "[OK] Script lanceur supprime : $launcherPath" -ForegroundColor Yellow
        $removed = $true
    }
    if ($removed) {
        Write-Host "[OK] Demarrage automatique de Jarvis desactive." -ForegroundColor Yellow
    } else {
        Write-Host "Aucun raccourci ni script lanceur trouve."
    }
    exit 0
}

if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}

$launcherTemplate = @'
<#
.SYNOPSIS
    Lanceur d'ouverture de session pour Jarvis avec logs rotatifs et gestion d'erreurs explicite :
    Ollama (:11434) -> Backend Jarvis (:4700) -> Daemon Vocal -> Open WebUI (:8080) -> Tailscale Serve (optionnel).
#>
$ErrorActionPreference = "Stop"

$projectRoot = "E:\JARVISPC"
$logsDir = Join-Path $projectRoot "logs"
$autostartLog = Join-Path $logsDir "autostart.log"
$enableTailscale = __ENABLE_TAILSCALE__

if (-not (Test-Path $logsDir)) {
    New-Item -ItemType Directory -Path $logsDir -Force | Out-Null
}

function Invoke-RotateLog {
    param(
        [string]$Path,
        [int64]$MaxBytes = 2097152,
        [int]$KeepCount = 3
    )
    try {
        if (-not (Test-Path $Path)) { return }
        $item = Get-Item $Path -ErrorAction Stop
        if ($item.Length -lt $MaxBytes) { return }
        for ($i = $KeepCount; $i -ge 1; $i--) {
            $src = if ($i -eq 1) { $Path } else { "$Path.$($i - 1)" }
            $dst = "$Path.$i"
            if (Test-Path $dst) { Remove-Item $dst -Force -ErrorAction SilentlyContinue }
            if (Test-Path $src) { Move-Item $src $dst -Force -ErrorAction SilentlyContinue }
        }
    } catch {}
}

function Write-AutostartLog {
    param(
        [string]$Level,
        [string]$Message
    )
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "$ts [$Level] $Message"
    try {
        Invoke-RotateLog -Path $autostartLog -MaxBytes 2097152 -KeepCount 3
        Add-Content -Path $autostartLog -Value $line -Encoding UTF8
    } catch {}
}

Write-AutostartLog "INFO" "=== Demarrage automatique Jarvis (EnableTailscale=$enableTailscale) ==="

$venvScripts = "E:\JARVISPC\open-webui-venv\Scripts"
$openWebUiExe = Join-Path $venvScripts "open-webui.exe"
$voicePythonwExe = Join-Path $venvScripts "pythonw.exe"
$voiceScript = Join-Path $projectRoot "jarvis_voice.py"
$serverScript = Join-Path $projectRoot "server.py"
$hasFailure = $false

# Resoudre le Python systeme (hors open-webui-venv) avant d'enrichir le PATH
$pythonwExe = (Get-Command pythonw.exe -All -ErrorAction SilentlyContinue |
    Where-Object { $_.Source -notlike "*open-webui-venv*" } |
    Select-Object -First 1 -ExpandProperty Source)
if (-not $pythonwExe) {
    $pythonExeFallback = (Get-Command python.exe -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike "*open-webui-venv*" } |
        Select-Object -First 1 -ExpandProperty Source)
    if ($pythonExeFallback) {
        $pythonwExe = $pythonExeFallback
        Write-AutostartLog "WARN" "pythonw.exe introuvable hors venv, fallback sur $pythonwExe"
    }
}

if ($env:PATH -notlike "$venvScripts*") {
    $env:PATH = "$venvScripts;$env:PATH"
}

try {
    Set-Location $projectRoot
} catch {
    Write-AutostartLog "ERROR" "Impossible d'acceder au dossier $projectRoot : $($_.Exception.Message)"
    exit 1
}

# 0. Nettoyer d'eventuelles anciennes instances du daemon vocal
try {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*jarvis_voice.py*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
} catch {
    Write-AutostartLog "WARN" "Nettoyage jarvis_voice.py: $($_.Exception.Message)"
}

# 1. Demarrer Ollama (port 11434) si non actif
try {
    $ollamaListening = Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue
    if (-not $ollamaListening) {
        $ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
        if (-not $ollamaCmd) {
            Write-AutostartLog "ERROR" "Executable 'ollama' introuvable dans le PATH."
            $hasFailure = $true
        } else {
            $ollamaOut = Join-Path $logsDir "ollama_out.log"
            $ollamaErr = Join-Path $logsDir "ollama_err.log"
            Invoke-RotateLog -Path $ollamaOut -MaxBytes 5242880 -KeepCount 2
            Invoke-RotateLog -Path $ollamaErr -MaxBytes 5242880 -KeepCount 2
            $pOllama = Start-Process -FilePath $ollamaCmd.Source -ArgumentList "serve" -WindowStyle Hidden -RedirectStandardOutput $ollamaOut -RedirectStandardError $ollamaErr -PassThru
            Start-Sleep -Seconds 2
            if ($pOllama.HasExited) {
                Write-AutostartLog "ERROR" "Ollama s'est arrete prematurement (exit=$($pOllama.ExitCode)). Voir $ollamaErr"
                $hasFailure = $true
            } else {
                Write-AutostartLog "OK" "Ollama demarre (PID=$($pOllama.Id))."
            }
        }
    } else {
        Write-AutostartLog "INFO" "Ollama deja actif sur le port 11434."
    }
} catch {
    Write-AutostartLog "ERROR" "Echec demarrage Ollama : $($_.Exception.Message)"
    $hasFailure = $true
}

# 2. Demarrer le Backend Jarvis (port 4700) si non actif
try {
    $srvListening = Get-NetTCPConnection -LocalPort 4700 -State Listen -ErrorAction SilentlyContinue
    if (-not $srvListening) {
        if (-not $pythonwExe -or -not (Test-Path $pythonwExe)) {
            Write-AutostartLog "ERROR" "Python systeme introuvable pour lancer server.py."
            $hasFailure = $true
        } elseif (-not (Test-Path $serverScript)) {
            Write-AutostartLog "ERROR" "Script backend introuvable : $serverScript"
            $hasFailure = $true
        } else {
            $srvOut = Join-Path $logsDir "server_out.log"
            $srvErr = Join-Path $logsDir "server_err.log"
            Invoke-RotateLog -Path $srvOut -MaxBytes 5242880 -KeepCount 3
            Invoke-RotateLog -Path $srvErr -MaxBytes 5242880 -KeepCount 3
            $pSrv = Start-Process -FilePath $pythonwExe -ArgumentList $serverScript -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput $srvOut -RedirectStandardError $srvErr -PassThru
            $sw = [Diagnostics.Stopwatch]::StartNew()
            $srvReady = $false
            while ($sw.Elapsed.TotalSeconds -lt 15) {
                if ($pSrv.HasExited) {
                    $errTail = ""
                    if (Test-Path $srvErr) {
                        $errTail = (Get-Content $srvErr -Tail 5 -ErrorAction SilentlyContinue) -join " | "
                    }
                    Write-AutostartLog "ERROR" "Backend Jarvis (server.py) s'est arrete (exit=$($pSrv.ExitCode)): $errTail"
                    $hasFailure = $true
                    break
                }
                try {
                    $resp = Invoke-WebRequest -Uri "http://127.0.0.1:4700/api/status" -UseBasicParsing -TimeoutSec 2
                    if ($resp.StatusCode -eq 200) {
                        $srvReady = $true
                        break
                    }
                } catch {}
                Start-Sleep -Milliseconds 500
            }
            if ($srvReady) {
                Write-AutostartLog "OK" "Backend Jarvis pret sur http://127.0.0.1:4700 (PID=$($pSrv.Id))."
            } elseif (-not $pSrv.HasExited) {
                Write-AutostartLog "WARN" "Backend Jarvis demarre (PID=$($pSrv.Id)) mais /api/status n'a pas encore repondu sous 15s."
            }
        }
    } else {
        Write-AutostartLog "INFO" "Backend Jarvis deja actif sur le port 4700."
    }
} catch {
    Write-AutostartLog "ERROR" "Echec demarrage Backend Jarvis : $($_.Exception.Message)"
    $hasFailure = $true
}

# 3. Demarrer le Daemon Vocal Mains-Libres (System Tray, sans fenetre console)
try {
    if (-not (Test-Path $voicePythonwExe)) {
        Write-AutostartLog "ERROR" "pythonw.exe venv introuvable pour daemon vocal : $voicePythonwExe"
        $hasFailure = $true
    } elseif (-not (Test-Path $voiceScript)) {
        Write-AutostartLog "ERROR" "Script vocal introuvable : $voiceScript"
        $hasFailure = $true
    } else {
        $voiceOut = Join-Path $logsDir "voice_out.log"
        $voiceErr = Join-Path $logsDir "voice_err.log"
        Invoke-RotateLog -Path $voiceOut -MaxBytes 2097152 -KeepCount 2
        Invoke-RotateLog -Path $voiceErr -MaxBytes 2097152 -KeepCount 2
        $pVoice = Start-Process -FilePath $voicePythonwExe -ArgumentList $voiceScript -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput $voiceOut -RedirectStandardError $voiceErr -PassThru
        Start-Sleep -Seconds 1
        if ($pVoice.HasExited) {
            if ($pVoice.ExitCode -eq 0) {
                Write-AutostartLog "INFO" "Daemon vocal deja actif (sortie propre mutex)."
            } else {
                $vErrTail = ""
                if (Test-Path $voiceErr) {
                    $vErrTail = (Get-Content $voiceErr -Tail 5 -ErrorAction SilentlyContinue) -join " | "
                }
                Write-AutostartLog "ERROR" "Daemon vocal s'est arrete (exit=$($pVoice.ExitCode)): $vErrTail"
                $hasFailure = $true
            }
        } else {
            Write-AutostartLog "OK" "Daemon vocal demarre (PID=$($pVoice.Id))."
        }
    }
} catch {
    Write-AutostartLog "ERROR" "Echec demarrage Daemon Vocal : $($_.Exception.Message)"
    $hasFailure = $true
}

# 4. Configurer et demarrer Open WebUI (port 8080, strictement 127.0.0.1) si non actif
$env:DATA_DIR = "E:\JARVISPC\open-webui-data"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:OPENAI_API_BASE_URLS = "http://127.0.0.1:4700/v1"
$env:OPENAI_API_KEYS = "jarvis"
$env:OPENAI_API_KEY = "jarvis"
$env:AUDIO_TTS_ENGINE = "openai"
$env:AUDIO_TTS_OPENAI_API_BASE_URL = "http://127.0.0.1:4700/v1"
$env:AUDIO_TTS_OPENAI_API_KEY = "jarvis"
$env:AUDIO_TTS_VOICE = "fr-FR-HenriNeural"
$env:AUDIO_STT_ENGINE = "openai"
$env:AUDIO_STT_OPENAI_API_BASE_URL = "http://127.0.0.1:4700/v1"
$env:AUDIO_STT_OPENAI_API_KEY = "jarvis"
$env:AUDIO_TTS_SPLIT_ON = "punctuation"
$env:WEBUI_NAME = "J.A.R.V.I.S"

try {
    $webuiListening = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
    if (-not $webuiListening) {
        if (-not (Test-Path $openWebUiExe)) {
            Write-AutostartLog "ERROR" "open-webui.exe introuvable : $openWebUiExe"
            $hasFailure = $true
        } else {
            $owOut = Join-Path $logsDir "openwebui_out.log"
            $owErr = Join-Path $logsDir "openwebui_err.log"
            Invoke-RotateLog -Path $owOut -MaxBytes 5242880 -KeepCount 2
            Invoke-RotateLog -Path $owErr -MaxBytes 5242880 -KeepCount 2
            $pWebUi = Start-Process -FilePath $openWebUiExe -ArgumentList "serve", "--host", "127.0.0.1", "--port", "8080" -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput $owOut -RedirectStandardError $owErr -PassThru
            Start-Sleep -Seconds 2
            if ($pWebUi.HasExited) {
                $owTail = ""
                if (Test-Path $owErr) {
                    $owTail = (Get-Content $owErr -Tail 5 -ErrorAction SilentlyContinue) -join " | "
                }
                Write-AutostartLog "ERROR" "Open WebUI s'est arrete prematurement (exit=$($pWebUi.ExitCode)): $owTail"
                $hasFailure = $true
            } else {
                Write-AutostartLog "OK" "Open WebUI lance sur http://127.0.0.1:8080 (PID=$($pWebUi.Id))."
            }
        }
    } else {
        Write-AutostartLog "INFO" "Open WebUI deja actif sur le port 8080."
    }
} catch {
    Write-AutostartLog "ERROR" "Echec demarrage Open WebUI : $($_.Exception.Message)"
    $hasFailure = $true
}

# 5. Optionnel : Activer Tailscale Serve HTTPS (:443 -> 127.0.0.1:8080)
if ($enableTailscale) {
    try {
        $tsExe = (Get-Command tailscale -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
        if (-not $tsExe -and (Test-Path "C:\Program Files\Tailscale\tailscale.exe")) {
            $tsExe = "C:\Program Files\Tailscale\tailscale.exe"
        }
        if (-not $tsExe) {
            Write-AutostartLog "ERROR" "Tailscale demande (-EnableTailscale) mais tailscale.exe introuvable."
            $hasFailure = $true
        } else {
            $prevEAP = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $tsStatusOut = & $tsExe status 2>&1
            $tsStatusCode = $LASTEXITCODE
            if ($tsStatusCode -ne 0) {
                Write-AutostartLog "WARN" "Tailscale non connecte (code=$tsStatusCode): $($tsStatusOut -join ' ')"
            } else {
                $tsServeOut = & $tsExe serve --bg --https=443 http://127.0.0.1:8080 2>&1
                $tsServeCode = $LASTEXITCODE
                if ($tsServeCode -eq 0) {
                    Write-AutostartLog "OK" "Tailscale Serve HTTPS actif (:443 -> http://127.0.0.1:8080)."
                } else {
                    Write-AutostartLog "ERROR" "Tailscale Serve HTTPS a echoue (code=$tsServeCode): $($tsServeOut -join ' ')"
                    $hasFailure = $true
                }
            }
            $ErrorActionPreference = $prevEAP
        }
    } catch {
        Write-AutostartLog "ERROR" "Erreur configuration Tailscale Serve : $($_.Exception.Message)"
        $hasFailure = $true
    }
}

if ($hasFailure) {
    Write-AutostartLog "WARN" "Demarrage termine avec au moins une erreur. Consultez $logsDir"
    exit 1
} else {
    Write-AutostartLog "OK" "Tous les services Jarvis ont demarre correctement."
    exit 0
}
'@

$tsLiteral = if ($EnableTailscale) { '$true' } else { '$false' }
$launcherContent = $launcherTemplate.Replace("__ENABLE_TAILSCALE__", $tsLiteral)

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($launcherPath, $launcherContent + "`r`n", $utf8NoBom)

$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($shortcutPath)
$sc.TargetPath = "powershell.exe"
$sc.Arguments = "-WindowStyle Hidden -NoProfile -ExecutionPolicy Bypass -File `"$launcherPath`""
$sc.WorkingDirectory = $projectRoot
$sc.WindowStyle = 7
$sc.Description = "Demarrage automatique Jarvis (Ollama + Backend 4700 + Daemon Vocal + Open WebUI 8080)"
$sc.Save()

Write-Host "[OK] Jarvis demarrera automatiquement en arriere-plan a chaque demarrage de Windows !" -ForegroundColor Green
Write-Host "Logs rotatifs  : $logsDir\autostart.log"
Write-Host "Tailscale HTTPS: $EnableTailscale"
Write-Host "Lanceur cree   : $launcherPath"
Write-Host "Raccourci cree : $shortcutPath"
Write-Host "Pour desactiver : powershell -ExecutionPolicy Bypass -File E:\JARVISPC\install-autostart.ps1 -Uninstall"
