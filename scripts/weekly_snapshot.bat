@echo off
REM 每週門市快照。用 Windows 工作排程器每週固定時間執行(見 README「重跑」段)。
REM
REM 排程註冊(系統管理員 PowerShell,只需做一次)。不用 schtasks,因為它排不出
REM -StartWhenAvailable——個人電腦半夜多半關機,那一週的快照就永遠少一格:
REM   Register-ScheduledTask -TaskName "cvs-weekly-snapshot" -Force `
REM     -Action  (New-ScheduledTaskAction -Execute "%~f0") `
REM     -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 10:00) `
REM     -Settings(New-ScheduledTaskSettingsSet -StartWhenAvailable `
REM                 -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
REM                 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30))
setlocal
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist "data\snapshots" mkdir "data\snapshots"

".venv\Scripts\python.exe" "src\pipeline\snapshot.py" capture >> "data\snapshots\cron.log" 2>&1
REM capture 在「全部來源都失敗」時會以非零離開。必須先接住它:status 一定成功,
REM 若讓它跑在後面,批次檔回傳的就是 status 的 0,排程器歷程會顯示這週執行成功,
REM 於是一個每週靜默空轉的爬蟲可以幾個月都不被發現——那正是這次要防的失敗模式。
set CAPTURE_RC=%ERRORLEVEL%

".venv\Scripts\python.exe" "src\pipeline\snapshot.py" status >> "data\snapshots\cron.log" 2>&1

if not "%CAPTURE_RC%"=="0" (
    echo [cron] capture 失敗,離開碼 %CAPTURE_RC% >> "data\snapshots\cron.log"
)
endlocal & exit /b %CAPTURE_RC%
