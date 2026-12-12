@echo off
setlocal
call "%~dp0activate_realrun.cmd" setup || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
python -m pip check || exit /b 1
python -c "from util.environment import check_environment; check_environment(); from driver import backend; from pymobiledevice3.remote import userspace_tunnel"
exit /b %errorlevel%
