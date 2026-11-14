@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1

title Thermobox Launcher

rem --- 1. Locate Thermobox repository (contains godot\project.godot) ---
set "REPO_DIR="
if defined THERMOBOX_DIR call :try_repo "%THERMOBOX_DIR%"
if not defined REPO_DIR call :try_repo "%~dp0."
if not defined REPO_DIR call :try_repo "%~dp0Thermobox"
if not defined REPO_DIR call :try_cached_repo
if not defined REPO_DIR call :try_repo "%USERPROFILE%\Desktop\Thermobox"
if not defined REPO_DIR call :try_repo "%USERPROFILE%\OneDrive\Desktop\Thermobox"
if not defined REPO_DIR call :try_repo "%USERPROFILE%\Documents\Thermobox"

if not defined REPO_DIR (
    echo [Thermobox] ERROR: Could not locate Thermobox folder containing godot\project.godot.
    echo [Thermobox] Place Launch_Thermobox.bat in the Thermobox folder or set THERMOBOX_DIR.
    pause
    exit /b 1
)

if defined LOCALAPPDATA (
    if not exist "%LOCALAPPDATA%\Thermobox" mkdir "%LOCALAPPDATA%\Thermobox" >nul 2>&1
    >"%LOCALAPPDATA%\Thermobox\repo_dir.txt" echo %REPO_DIR%
)

rem --- 2. Locate Godot 4.x GUI binary (skip *_console.exe; prefer newest version) ---
set "GODOT_EXE="
if defined THERMOBOX_GODOT call :try_godot_file "%THERMOBOX_GODOT%"

if not defined GODOT_EXE call :scan_godot_root "%REPO_DIR%"
if not defined GODOT_EXE call :scan_godot_root "%~dp0."
if not defined GODOT_EXE call :scan_godot_root "%USERPROFILE%\Desktop"
if not defined GODOT_EXE call :scan_godot_root "%USERPROFILE%\OneDrive\Desktop"
if not defined GODOT_EXE call :scan_godot_root "%USERPROFILE%\Downloads"
if not defined GODOT_EXE call :scan_godot_root "%LOCALAPPDATA%\Programs"
if not defined GODOT_EXE call :scan_godot_root "%ProgramFiles%"
if not defined GODOT_EXE call :scan_godot_root "%ProgramFiles(x86)%"
if not defined GODOT_EXE call :scan_godot_root "%LOCALAPPDATA%\Microsoft\WinGet\Packages"

if not defined GODOT_EXE (
    for %%N in (godot4.exe godot.exe) do (
        for /f "delims=" %%P in ('where %%N 2^>nul') do call :try_godot_file "%%~fP"
    )
)

if not defined GODOT_EXE (
    echo [Thermobox] ERROR: Could not find Godot executable ^(Godot_v4*.exe^).
    echo [Thermobox] Put Godot on Desktop, inside %REPO_DIR%, in PATH, or set THERMOBOX_GODOT.
    pause
    exit /b 1
)

rem --- 3. Verify Python runtime for scripts\godot_server.py ---
set "PY_OK="
if exist "%REPO_DIR%\venv\Scripts\python.exe" (
    set "PY_OK=1"
    set "PATH=%REPO_DIR%\venv\Scripts;%PATH%"
) else (
    where python >nul 2>&1 && set "PY_OK=1"
)

if not defined PY_OK (
    echo [Thermobox] ERROR: Python runtime not found ^(%REPO_DIR%\venv\Scripts\python.exe or PATH^).
    echo [Thermobox] Create venv or install Python 3 before launching Thermobox.
    pause
    exit /b 1
)

if not exist "%REPO_DIR%\scripts\godot_server.py" (
    echo [Thermobox] ERROR: Missing server script "%REPO_DIR%\scripts\godot_server.py".
    pause
    exit /b 1
)

rem --- 4. Self-heal Godot script class cache if missing (fresh clone / cleanup / upgrade) ---
if not exist "%REPO_DIR%\godot\.godot\global_script_class_cache.cfg" (
    echo [Thermobox] Initializing Godot script cache ^(first launch after clone/clean^)...
    "%GODOT_EXE%" --headless --rendering-driver opengl3 --path "%REPO_DIR%\godot" --import --quit >nul 2>&1
)

set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"

rem --- 5. Synchronous CLI mode when automation/headless flags are passed; otherwise detach GUI ---
set "_SYNC_MODE="
for %%A in (%*) do (
    if /i "%%~A"=="--headless" set "_SYNC_MODE=1"
    if /i "%%~A"=="--check-only" set "_SYNC_MODE=1"
    if /i "%%~A"=="--script" set "_SYNC_MODE=1"
    if /i "%%~A"=="--quit" set "_SYNC_MODE=1"
    if /i "%%~A"=="--wait" set "_SYNC_MODE=1"
)

if not defined _SYNC_MODE goto :launch_gui
set "_CLI_EXE=%GODOT_EXE%"
for %%G in ("%GODOT_EXE%") do (
    if exist "%%~dpnG_console.exe" set "_CLI_EXE=%%~dpnG_console.exe"
)
pushd "%REPO_DIR%" >nul
"%_CLI_EXE%" --path "%REPO_DIR%\godot" --rendering-driver opengl3 %*
set "_RC=%errorlevel%"
popd >nul
exit /b %_RC%

:launch_gui
start "Thermobox" /D "%REPO_DIR%" "%GODOT_EXE%" --path "%REPO_DIR%\godot" --rendering-driver opengl3 %*
if errorlevel 1 (
    echo [Thermobox] ERROR: Failed to launch "%GODOT_EXE%".
    pause
    exit /b 1
)
exit /b 0

:try_repo
if defined REPO_DIR exit /b 0
set "_cand=%~1"
if not defined _cand exit /b 0
if exist "%_cand%\godot\project.godot" (
    for %%I in ("%_cand%") do set "REPO_DIR=%%~fI"
)
exit /b 0

:try_cached_repo
if defined REPO_DIR exit /b 0
if not exist "%LOCALAPPDATA%\Thermobox\repo_dir.txt" exit /b 0
for /f "usebackq delims=" %%R in ("%LOCALAPPDATA%\Thermobox\repo_dir.txt") do call :try_repo "%%~R"
exit /b 0

:scan_godot_root
if defined GODOT_EXE exit /b 0
set "_root=%~1"
if not defined _root exit /b 0
if not exist "%_root%" exit /b 0
for /f "delims=" %%E in ('dir /b /o-n "%_root%\Godot*" 2^>nul') do call :try_godot_entry "%_root%\%%E"
exit /b 0

:try_godot_entry
if defined GODOT_EXE exit /b 0
set "_entry=%~1"
if not defined _entry exit /b 0
for %%A in ("%_entry%") do set "_attr=%%~aA"
if /i "%_attr:~0,1%"=="d" (
    for /f "delims=" %%F in ('dir /b /a-d /o-n "%_entry%\Godot*.exe" 2^>nul') do call :try_godot_file "%_entry%\%%F"
    exit /b 0
)
if /i "%~x1"==".exe" call :try_godot_file "%_entry%"
exit /b 0

:try_godot_file
if defined GODOT_EXE exit /b 0
set "_file=%~1"
if not defined _file exit /b 0
if not exist "%_file%" exit /b 0
for %%A in ("%_file%") do set "_fattr=%%~aA"
if /i "%_fattr:~0,1%"=="d" exit /b 0
echo "%~nx1" | findstr /i "console" >nul 2>&1 && exit /b 0
for %%I in ("%_file%") do set "GODOT_EXE=%%~fI"
exit /b 0
