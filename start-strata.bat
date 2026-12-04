@echo off
title STRATA - Serveur OpenAI-compatible pour Jarvis et Open WebUI (port 8091)
set "NO_PAUSE=0"
for %%A in (%*) do (
    if /i "%%~A"=="--no-pause" set "NO_PAUSE=1"
)

set "STRATA_DIR=E:\Strata-0.2.19\Strata-0.2.19"
set "STRATA_BAT=%STRATA_DIR%\START-HERE.bat"

if not exist "%STRATA_BAT%" (
    echo [ERREUR] Strata introuvable : "%STRATA_BAT%"
    echo Verifiez que Strata 0.2.19 est bien installe dans "%STRATA_DIR%".
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo Demarrage de Strata sur http://127.0.0.1:8091/v1 ...
echo (Port 8091 choisi pour ne pas entrer en conflit avec Open WebUI sur 8080)
cd /d "%STRATA_DIR%"
call "%STRATA_BAT%" --host 127.0.0.1 --port 8091 --api-key strata --no-browser
set "STRATA_ERR=%ERRORLEVEL%"
if not "%STRATA_ERR%"=="0" (
    echo [WARN] Strata s'est termine avec le code %STRATA_ERR%.
)
if "%NO_PAUSE%"=="0" pause
exit /b %STRATA_ERR%
