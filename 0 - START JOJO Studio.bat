@echo off
rem The band is measured, not guessed: kokoro-onnx and onnxruntime run on 3.14, and the rest
rem of requirements.txt refuses 3.10 and older. A newer python.exe than 3.14
rem is not an upgrade for JOJO -- it is a failed install, so this file refuses
rem to launch it instead of letting the app die on a missing module.
cd /d "%~dp0"
set PY=
where pythonw >nul 2>&1
if not errorlevel 1 set PY=pythonw
if not "%PY%"=="" goto probe
where python >nul 2>&1
if not errorlevel 1 set PY=python
if not "%PY%"=="" goto probe
where py >nul 2>&1
if not errorlevel 1 set PY=py
if not "%PY%"=="" goto probe_py
goto noviable
:probe
%PY% -c "import sys;v=sys.version_info[:2];sys.exit(0 if v>=(3,11) and v<=(3,14) else 1)" >nul 2>&1
if errorlevel 1 goto noviable
if "%PY%"=="pythonw" goto launch
goto launch_console
:probe_py
py -3.14 --version >nul 2>&1
if not errorlevel 1 goto use_314
py -3.13 --version >nul 2>&1
if not errorlevel 1 goto use_313
py -3.12 --version >nul 2>&1
if not errorlevel 1 goto use_312
py -3.11 --version >nul 2>&1
if not errorlevel 1 goto use_311
goto noviable
:use_314
start "" /min py -3.14 app.py
exit /b 0
:use_314
start "" /min py -3.14 app.py
exit /b 0
:use_314
start "" /min py -3.14 app.py
exit /b 0
:use_313
start "" /min py -3.13 app.py
exit /b 0
:use_312
start "" /min py -3.12 app.py
exit /b 0
:use_311
start "" /min py -3.11 app.py
exit /b 0
:launch
start "" /min pythonw app.py
exit /b 0
:launch_console
start "" /min python app.py
exit /b 0
:noviable
powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('JOJO Studio runs on Python 3.11, 3.12, 3.13 or 3.14.' + [char]10 + [char]10 + 'This PC has no Python in that band on PATH, so JOJO will not start. python.org hands out a NEWER build than JOJO''s packages accept -- open its release list and pick 3.14, 3.13, 3.12 or 3.11, then tick ''Add python.exe to PATH'' during setup. Then run 1 - First Time Setup, or the JOJO installer again.', 'JOJO Studio')"
exit /b 1
