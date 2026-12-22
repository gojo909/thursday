@echo off
title THURSDAY
cd /d "%~dp0"

rem Prefer the project virtual environment when it exists.
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

%PY% -c "import requests, pyautogui, PIL, numpy, sounddevice, webview, pyttsx3, speech_recognition, pocketsphinx, dotenv" 2>nul
if errorlevel 1 (
    echo [Thursday] installing dependencies - one time only...
    %PY% -m pip install -r requirements.txt --disable-pip-version-check
)

echo [Thursday] launching THURSDAY..
%PY% server.py %*

echo.
echo [Thursday] exited.
pause
