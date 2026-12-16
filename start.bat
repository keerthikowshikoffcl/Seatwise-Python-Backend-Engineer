@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
title Seatwise - Local server
if not exist "serve.py" goto location_error
if not exist "requirements.txt" goto location_error
set "PROJECT_ENV=.venv"
set "READY="
set "CREATE_FAILED="
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "PYTHONHOME="
set "PYTHONPATH="
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
if not defined PORT set "PORT=8101"
echo [1/3] Checking for 64-bit Python 3.11 to 3.14...
if not exist ".venv" goto discover
call :checkenv
if defined READY goto packages
echo Keeping the existing .venv folder intact. Trying .venv-win instead.
set "PROJECT_ENV=.venv-win"
if not exist ".venv-win" goto discover
call :checkenv
if defined READY goto packages
echo The existing local environments cannot run this project.
echo Extract a fresh copy into a new folder and run start.bat there.
goto failure

:discover
call :detect
if defined READY goto packages
if defined CREATE_FAILED goto environment_error
echo No compatible 64-bit Python installation was detected.
echo Python versions reported by the Windows launcher, if installed:
py --list 2>&1
where winget.exe >nul 2>&1
if errorlevel 1 goto manual
echo.
echo The optional installation uses Windows Package Manager for your user account.
choice /C YN /M "Install Python 3.12 now"
if errorlevel 2 goto manual
if not errorlevel 1 goto manual
winget install --id Python.Python.3.12 --exact --scope user --source winget
if errorlevel 1 goto manual
call :detect
if defined READY goto packages
if defined CREATE_FAILED goto environment_error
echo Close this window and double-click start.bat again to refresh your PATH.
goto failure

:detect
rem Check registered runtimes before selecting one. Do not request missing versions.
for %%V in (3.12 3.13 3.11 3.14) do if not defined READY call :registered %%V
if defined READY exit /b 0
for %%V in (312 313 311 314) do if not defined READY call :installed %%V
if defined READY exit /b 0
call :try python.exe
if not defined READY call :try python3.exe
exit /b 0

:registered
py -0p 2>&1 | "%SystemRoot%\System32\findstr.exe" /L /C:"%~1" >nul
if errorlevel 1 exit /b 0
call :try py -%~1
exit /b 0

:installed
if exist "%LocalAppData%\Programs\Python\Python%~1\python.exe" call :try "%LocalAppData%\Programs\Python\Python%~1\python.exe"
if defined READY exit /b 0
if exist "%ProgramFiles%\Python%~1\python.exe" call :try "%ProgramFiles%\Python%~1\python.exe"
exit /b 0

:try
%* -I -c "import sys,struct,venv,ensurepip,sqlite3; sys.exit(0 if sys.version_info[:2] in [(3,11),(3,12),(3,13),(3,14)] and struct.calcsize('P')==8 else 1)" >nul 2>&1
if errorlevel 1 exit /b 0
echo Creating local environment with the following interpreter:
%* -I -c "import sys; print(sys.executable, sys.version.split()[0])"
%* -I -m venv "%PROJECT_ENV%"
if errorlevel 1 goto create_failed
call :checkenv
if defined READY exit /b 0
:create_failed
set "CREATE_FAILED=1"
exit /b 0

:checkenv
if not exist "%PROJECT_ENV%\Scripts\python.exe" exit /b 0
"%PROJECT_ENV%\Scripts\python.exe" -I -c "import sys,struct,sqlite3,pip; sys.exit(0 if sys.prefix!=sys.base_prefix and sys.version_info[:2] in [(3,11),(3,12),(3,13),(3,14)] and struct.calcsize('P')==8 else 1)" >nul 2>&1
if not errorlevel 1 set "READY=1"
exit /b 0

:packages
set "APP_PY=%PROJECT_ENV%\Scripts\python.exe"
"%APP_PY%" --version
echo [2/3] Checking project dependencies. First setup needs internet access.
"%APP_PY%" -m pip install -q -r requirements.txt
if errorlevel 1 goto dependencies_error
echo [3/3] Starting Seatwise. Keep this window open.
echo Open http://127.0.0.1:%PORT% after Uvicorn starts. Press Ctrl+C to stop.
"%APP_PY%" serve.py
if errorlevel 1 goto server_error
popd
exit /b 0

:location_error
echo Extract the entire ZIP first. Keep start.bat next to serve.py and requirements.txt.
goto failure
:manual
echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/
echo Then close this window and run start.bat again.
echo To install with WinGet, run this command in Command Prompt:
echo winget install --id Python.Python.3.12 --exact --scope user --source winget
goto failure
:environment_error
echo Python was detected but could not create the virtual environment.
echo Check the error above and extract the ZIP to a short writable folder.
goto failure
:dependencies_error
echo Python is working. Package installation failed. Check the pip error above.
goto failure
:server_error
echo The server exited. Check the error above and whether port %PORT% is busy.
:failure
popd
pause
exit /b 1
