@echo off
title JARVIS - Open WebUI + Backend PC (100%% Local)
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

echo [3/4] Demarrage d'Open WebUI sur http://127.0.0.1:8080 ...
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
