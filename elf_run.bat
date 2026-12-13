@echo off
cd /d "%~dp0"
python elf_run.py %*
if errorlevel 1 pause
