@echo off
setlocal
call "%~dp0activate_realrun.cmd" || goto failed
python desktop_app.py
if not errorlevel 1 exit /b 0
:failed
echo Check RealRun with setup_realrun_windows.cmd
pause
exit /b 1
