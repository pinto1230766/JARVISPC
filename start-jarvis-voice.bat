@echo off
title JARVIS - Daemon Vocal Mains-Libres (Hey Jarvis / Alt+J)
cd /d E:\JARVISPC

set "NO_PAUSE=0"
for %%A in (%*) do (
    if /i "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

set "PATH=E:\JARVISPC\open-webui-venv\Scripts;%PATH%"

echo Nettoyage d'eventuelles anciennes instances de jarvis_voice.py...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*jarvis_voice.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

if not exist "E:\JARVISPC\open-webui-venv\Scripts\python.exe" (
    echo [ERREUR] Python introuvable : E:\JARVISPC\open-webui-venv\Scripts\python.exe
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

if not exist "E:\JARVISPC\jarvis_voice.py" (
    echo [ERREUR] Script introuvable : E:\JARVISPC\jarvis_voice.py
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo Demarrage du Daemon Vocal J.A.R.V.I.S (Hey Jarvis / Alt+J)...
"E:\JARVISPC\open-webui-venv\Scripts\python.exe" E:\JARVISPC\jarvis_voice.py
set "VOICE_ERR=%ERRORLEVEL%"
if not "%VOICE_ERR%"=="0" (
    echo [WARN] Daemon Vocal termine avec le code %VOICE_ERR%.
    if "%NO_PAUSE%"=="0" pause
)
exit /b %VOICE_ERR%
