@echo off
rem BIRD GAME 3 - installer launcher (Windows 10/11)
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0installer\install.ps1"
if errorlevel 1 pause
