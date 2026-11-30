@echo off
title SynthScan
cd /d "%~dp0"
if exist "%~dp0dist\native\SynthScan.exe" (
    start "" "%~dp0dist\native\SynthScan.exe" %*
) else (
    start "" pythonw "%~dp0native_control.py" --launch
)
exit /b
