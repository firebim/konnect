@echo off
rem Scheduled run (Task Scheduler "konnect-pipeline", weekdays 12:00 and 17:00). See README.md in this folder.
rem Runs the code in this working folder as it is, on any branch that has this file
rem (old branches without the new pipeline have no run.cmd, so nothing runs there).
set REPO=C:\Users\luke2\Desktop\claude\vibecoding_challenge
set LOG=C:\konnect-data\logs\run.log
cd /d %REPO%\backend
echo %date% %time% start>> %LOG%
"C:\Users\luke2\AppData\Local\Programs\Python\Python313\Scripts\uv.exe" run --no-sync --env-file "%REPO%\.env" python -m konnect.pipeline.run >> %LOG% 2>&1
