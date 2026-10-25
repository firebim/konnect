@echo off
rem Scheduled run (Task Scheduler "konnect-pipeline", weekdays 12:00 and 17:00). See README.md in this folder.
rem Runs the code in this working folder as it is. Skips when another branch is checked out.
set REPO=C:\Users\luke2\Desktop\claude\vibecoding_challenge
set BRANCH=feat/new-pipeline
set LOG=C:\konnect-data\logs\run.log
cd /d %REPO%\backend
for /f %%b in ('"C:\Program Files\Git\cmd\git.exe" branch --show-current') do set NOW=%%b
if not "%NOW%"=="%BRANCH%" (
  echo %date% %time% skipped: checked out branch is "%NOW%", not %BRANCH%>> %LOG%
  exit /b 0
)
echo %date% %time% start>> %LOG%
"C:\Users\luke2\AppData\Local\Programs\Python\Python313\Scripts\uv.exe" run --no-sync --env-file "%REPO%\.env" python -m konnect.pipeline.run >> %LOG% 2>&1
