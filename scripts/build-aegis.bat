@echo off
REM ============================================================================
REM  build-aegis.bat - Compilation release du greffon Rust aegis-audit
REM  Depot : jarvispc (E:\JARVISPC)
REM  Cible : E:\JARVISPC\aegis-audit\target\release\aegis-audit.exe
REM  Usage : scripts\build-aegis.bat
REM  NOTE  : target\ est ignore par le versionnage (.gitignore local).
REM ============================================================================

setlocal

REM Resolve l'arborescence depuis ce script (scripts\ -> depot)
REM ~dp0 inclut le backslash final ; on supprime \scripts pour remonter au depot.
set "REPO_ROOT=%~dp0"
set "REPO_ROOT=%REPO_ROOT:~0,-1%"
set "REPO_ROOT=%REPO_ROOT:\scripts=%"
set "AEGIS_DIR=%REPO_ROOT%\aegis-audit"
set "BIN=%AEGIS_DIR%\target\release\aegis-audit.exe"

echo.
echo ============================================================================
echo   Aegis Audit - compilation release (Rust / cargo)
echo   Depot : %REPO_ROOT%
echo   Cible : %AEGIS_DIR%
echo ============================================================================
echo.

if not exist "%AEGIS_DIR%\Cargo.toml" (
    echo [ERREUR] Cargo.toml absent dans %AEGIS_DIR%
    echo         La source aegis-audit est-elle bien presente ?
    goto :err
)

REM Verifie la presence du compilateur Rust
where cargo >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] cargo introuvable. Installe Rust via rustup puis relance le script.
    goto :err
)

echo [1/2] Compilation en release...
echo.
pushd "%AEGIS_DIR%"
call cargo build --release > "%AEGIS_DIR%\target\build-aegis.log" 2>&1
type "%AEGIS_DIR%\target\build-aegis.log"
set "CARGO_EXIT=%errorlevel%"
popd

if %CARGO_EXIT% neq 0 (
    echo.
    echo [ERREUR] La compilation cargo a echoue avec le code %CARGO_EXIT%.
    goto :err
)

echo.
echo [2/2] Verification de l'artefact...
if not exist "%BIN%" (
    echo [ERREUR] Binaire attendu absent : %BIN%
    goto :err
)

for %%I in ("%BIN%") do echo       Binaire produit : %BIN% (%%~zI octets)

echo.
echo ============================================================================
echo   Succes - binaire aegis pret a etre greffe dans Jarvis.
echo ============================================================================
echo.
endlocal
exit /b 0

:err
echo.
echo ============================================================================
echo   Echec de la compilation. Verifie la presence de la source et de rustup.
echo ============================================================================
echo.
endlocal
exit /b 1
