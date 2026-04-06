@echo off
:: ═══════════════════════════════════════════════════════════════
::  JARVIS Setup Script for Windows
::  Run as: setup.bat
:: ═══════════════════════════════════════════════════════════════
echo.
echo  ======================================================
echo   JARVIS - AI Voice Automation Agent Setup
echo  ======================================================
echo.

:: Check Python version
python --version 2>NUL
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python not found. Please install Python 3.10+ from python.org
    pause
    exit /b 1
)

echo [1/4] Upgrading pip...
python -m pip install --upgrade pip

echo.
echo [2/4] Installing core dependencies...
pip install customtkinter psutil PyYAML requests Pillow pyttsx3 SpeechRecognition keyboard pyautogui

echo.
echo [3/4] Installing PyAudio (may require pipwin on some systems)...
pip install pyaudio
if %ERRORLEVEL% NEQ 0 (
    echo   PyAudio direct install failed - trying pipwin...
    pip install pipwin
    pipwin install pyaudio
)

echo.
echo [4/4] Optional: pycaw for Windows volume control...
pip install pycaw comtypes

echo.
echo  ======================================================
echo   Setup complete!
echo   Run JARVIS with:  python main.py
echo  ======================================================
echo.
echo   OPTIONAL extras (uncomment in requirements.txt first):
echo     pip install faster-whisper     (offline STT)
echo     pip install pvporcupine        (hardware wake word)
echo.
pause
