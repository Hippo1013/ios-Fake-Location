@echo off
setlocal
call "%~dp0activate_realrun.cmd" setup || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
python -m pip check || exit /b 1
python -c "from pymobiledevice3.remote import userspace_tunnel; from pymobiledevice3.services.dvt.instruments import location_simulation"
exit /b %errorlevel%
