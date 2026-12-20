@echo off
cd /d "%~dp0"
echo Installing JOJO Studio requirements...
where py >nul 2>&1
if not errorlevel 1 (set PY=py) else (set PY=python)
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements.txt
echo Installing CPU torch for scene matching (one time, ~200MB)...
%PY% -m pip install --index-url https://download.pytorch.org/whl/cpu torch
where ffmpeg >nul 2>&1
if errorlevel 1 echo NOTE: ffmpeg not found. Run: winget install Gyan.FFmpeg
if not exist .env copy .env.example .env
echo.
echo Done. Edit .env to add your keys (see README.txt STEP 2), then double-click 0 - START JOJO Studio.
pause
