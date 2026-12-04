@echo off
title JARVIS - Open WebUI (Mode Tailscale HTTPS Securise)
cd /d E:\JARVISPC

set "NO_PAUSE=0"
for %%A in (%*) do (
    if /i "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

set "JARVIS_PYTHON="
for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined JARVIS_PYTHON if /i not "%%~dpP"=="E:\JARVISPC\open-webui-venv\Scripts\" set "JARVIS_PYTHON=%%P"
)
if not defined JARVIS_PYTHON set "JARVIS_PYTHON=python"
set "PATH=E:\JARVISPC\open-webui-venv\Scripts;%PATH%"

echo Nettoyage d'eventuelles anciennes instances (ports 4700, 8080 et jarvis_voice.py)...
powershell -NoProfile -Command "foreach ($p in 4700,8080) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } }; Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*jarvis_voice.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

echo [0/4] Verification et demarrage d'Ollama (port 11434)...
powershell -NoProfile -Command "if (-not (Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue)) { Start-Process -FilePath 'ollama' -ArgumentList 'serve' -WindowStyle Hidden; Start-Sleep -Seconds 2 }"

echo [1/4] Demarrage du Backend Jarvis (outils PC, Skills, Voix FR) sur http://127.0.0.1:4700 ...
start "Jarvis Backend" /min "%JARVIS_PYTHON%" E:\JARVISPC\server.py

echo Attente du demarrage du Backend Jarvis (max 10s)...
powershell -NoProfile -Command "$sw = [Diagnostics.Stopwatch]::StartNew(); $ready = $false; while ($sw.Elapsed.TotalSeconds -lt 10) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:4700/api/status' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { $ready = $true; break } } catch {}; Start-Sleep -Milliseconds 500 }; if ($ready) { Write-Host '[OK] Backend Jarvis pret sur http://127.0.0.1:4700' } else { Write-Host '[WARN] Backend Jarvis non pret apres 10s, poursuite du lancement...' }"

echo [2/4] Demarrage du Daemon Vocal Mains-Libres (Hey Jarvis / Alt+J) dans le System Tray...
if exist "E:\JARVISPC\open-webui-venv\Scripts\pythonw.exe" (
    start "" "E:\JARVISPC\open-webui-venv\Scripts\pythonw.exe" E:\JARVISPC\jarvis_voice.py
) else (
    echo [WARN] E:\JARVISPC\open-webui-venv\Scripts\pythonw.exe introuvable, daemon vocal ignore.
)

echo [3/4] Verification de Tailscale et configuration du proxy HTTPS (Tailscale Serve)...
set "TAILSCALE_EXE="
for /f "delims=" %%T in ('where tailscale 2^>nul') do (
    if not defined TAILSCALE_EXE set "TAILSCALE_EXE=%%T"
)
if not defined TAILSCALE_EXE if exist "C:\Program Files\Tailscale\tailscale.exe" (
    set "TAILSCALE_EXE=C:\Program Files\Tailscale\tailscale.exe"
)

if not defined TAILSCALE_EXE (
    echo [WARN] Tailscale CLI introuvable sur ce PC.
    echo        Installez Tailscale puis executez :
    echo          tailscale up
    echo          tailscale serve --bg --https=443 http://127.0.0.1:8080
    echo        Open WebUI reste strictement local sur http://127.0.0.1:8080 ^(jamais 0.0.0.0^).
) else (
    "%TAILSCALE_EXE%" status >nul 2>&1
    if errorlevel 1 (
        echo [WARN] Tailscale n'est pas connecte ^(tailscale status en echec^).
        echo        Guide rapide :
        echo          1. Ouvrez l'application Tailscale ou executez : tailscale up
        echo          2. Activez MagicDNS et HTTPS Certificates dans https://login.tailscale.com/admin/dns
        echo          3. Relancez ce script ou executez : tailscale serve --bg --https=443 http://127.0.0.1:8080
        echo        Open WebUI reste strictement lie a 127.0.0.1:8080 ^(aucune exposition 0.0.0.0 en clair^).
    ) else (
        "%TAILSCALE_EXE%" status
        "%TAILSCALE_EXE%" serve --bg --https=443 http://127.0.0.1:8080
        if errorlevel 1 (
            echo.
            echo [WARN] Impossible d'activer Tailscale Serve HTTPS automatiquement.
            echo        Si Tailscale Serve / HTTPS n'est pas encore active sur votre tailnet :
            echo          1. Ouvrez https://login.tailscale.com/admin/dns
            echo          2. Activez "MagicDNS" et "HTTPS Certificates"
            echo          3. Executez : "%TAILSCALE_EXE%" serve --bg --https=443 http://127.0.0.1:8080
            echo        Par securite, Open WebUI reste uniquement sur 127.0.0.1:8080 ^(jamais 0.0.0.0^).
            echo.
        ) else (
            echo [OK] Tailscale Serve HTTPS actif sur le port 443 -> http://127.0.0.1:8080
            "%TAILSCALE_EXE%" serve status
        )
    )
)

echo [4/4] Demarrage d'Open WebUI en ecoute locale stricte sur http://127.0.0.1:8080 ...
echo Sur ce PC     : http://127.0.0.1:8080
echo Sur telephone : https://[nom-machine].[tailnet].ts.net ^(via Tailscale Serve HTTPS^)
set DATA_DIR=E:\JARVISPC\open-webui-data
set OLLAMA_BASE_URL=http://127.0.0.1:11434
set OPENAI_API_BASE_URLS=http://127.0.0.1:4700/v1
set OPENAI_API_KEYS=jarvis
set OPENAI_API_KEY=jarvis
set AUDIO_TTS_ENGINE=openai
set AUDIO_TTS_OPENAI_API_BASE_URL=http://127.0.0.1:4700/v1
set AUDIO_TTS_OPENAI_API_KEY=jarvis
set AUDIO_TTS_VOICE=fr-FR-HenriNeural
set AUDIO_STT_ENGINE=openai
set AUDIO_STT_OPENAI_API_BASE_URL=http://127.0.0.1:4700/v1
set AUDIO_STT_OPENAI_API_KEY=jarvis
set AUDIO_TTS_SPLIT_ON=punctuation
set WEBUI_NAME=J.A.R.V.I.S

if not exist "E:\JARVISPC\open-webui-venv\Scripts\open-webui.exe" (
    echo [ERREUR] open-webui.exe introuvable : E:\JARVISPC\open-webui-venv\Scripts\open-webui.exe
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo Ouverture automatique du navigateur des que Open WebUI est pret...
start "" /b powershell -NoProfile -Command "for ($i=0; $i -lt 60; $i++) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { Start-Process 'http://127.0.0.1:8080'; break } } catch {}; Start-Sleep -Seconds 1 }"
E:\JARVISPC\open-webui-venv\Scripts\open-webui.exe serve --host 127.0.0.1 --port 8080
set "WEBUI_ERR=%ERRORLEVEL%"
if "%NO_PAUSE%"=="0" pause
exit /b %WEBUI_ERR%
