@echo off
setlocal

set "PROJECT_DIR=%~dp0"
set "CONDA_BAT="

if defined CONDA_EXE (
    for %%I in ("%CONDA_EXE%") do set "CONDA_BAT=%%~dpIconda.bat"
)

if not exist "%CONDA_BAT%" set "CONDA_BAT=%USERPROFILE%\anaconda3\condabin\conda.bat"
if not exist "%CONDA_BAT%" set "CONDA_BAT=%USERPROFILE%\miniconda3\condabin\conda.bat"
if not exist "%CONDA_BAT%" set "CONDA_BAT=C:\ProgramData\anaconda3\condabin\conda.bat"
if not exist "%CONDA_BAT%" set "CONDA_BAT=C:\ProgramData\miniconda3\condabin\conda.bat"
if not exist "%CONDA_BAT%" set "CONDA_BAT=D:\Anaconda\condabin\conda.bat"

if not exist "%CONDA_BAT%" (
    echo conda.bat not found.
    pause
    exit /b 1
)

call "%CONDA_BAT%" activate RealRun
if errorlevel 1 (
    echo Failed to activate RealRun.
    pause
    exit /b 1
)

cd /d "%PROJECT_DIR%"
python -m PyInstaller --clean --noconfirm FakeLocation.spec

if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)

echo.
echo Build completed: "%PROJECT_DIR%dist\FakeLocation\FakeLocation.exe"
pause
