@echo off
REM 每週門市快照。用 Windows 工作排程器每週固定時間執行(見 README「重跑」段)。
REM 排程註冊(系統管理員 PowerShell,只需做一次):
REM   schtasks /create /tn "cvs-weekly-snapshot" /tr "\"%~f0\"" /sc weekly /d MON /st 03:00
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist "data\snapshots" mkdir "data\snapshots"
".venv\Scripts\python.exe" "src\pipeline\snapshot.py" capture >> "data\snapshots\cron.log" 2>&1
".venv\Scripts\python.exe" "src\pipeline\snapshot.py" status >> "data\snapshots\cron.log" 2>&1
endlocal
