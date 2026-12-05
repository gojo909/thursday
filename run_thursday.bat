@echo off
title THURSDAY
cd /d "%~dp0"

python -c "import requests, pyautogui, PIL, numpy, sounddevice, webview, pyttsx3, speech_recognition, pocketsphinx, dotenv" 2>nul
if errorlevel 1 (
    echo [Thursday] installing dependencies - one time only...
    pip install -r requirements.txt --disable-pip-version-check
)

echo [Thursday] launching THURSDAY..
python server.py %*

echo.
echo [Thursday] exited.
pause
