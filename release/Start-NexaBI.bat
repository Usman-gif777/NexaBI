@echo off
title NexaBI
cd /d "%~dp0"
where py >nul 2>nul && (py -3 nexabi_launcher.py %* & goto :done)
where python >nul 2>nul && (python nexabi_launcher.py %* & goto :done)
echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.
:done
if errorlevel 1 pause
