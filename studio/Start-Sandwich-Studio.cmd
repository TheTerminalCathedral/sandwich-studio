@echo off
rem Double-click to open your comic. Nothing on the command line is used.
title Sandwich Studio
if not "%~1"=="" goto dropped
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\open-studio.ps1"
if not errorlevel 1 exit 0
pause
exit 2
:dropped
echo Double-click this file instead. It asks which comic to open, and you can drag the folder into that window.
pause
exit 2
