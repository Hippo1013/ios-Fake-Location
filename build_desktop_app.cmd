@echo off
setlocal
call "%~dp0activate_realrun.cmd" || exit /b 1
python -c "from util.environment import check_environment; check_environment()" || exit /b 1
python -m PyInstaller --clean --noconfirm FakeLocation.spec || exit /b 1
echo Built "%CD%\dist\FakeLocation\FakeLocation.exe"
