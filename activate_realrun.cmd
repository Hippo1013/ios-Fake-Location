@echo off
rem Called by the setup, build and launcher scripts in their own setlocal scope.
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "CONDA_BAT="
if defined CONDA_EXE for %%I in ("%CONDA_EXE%") do if exist "%%~dpI..\condabin\conda.bat" set "CONDA_BAT=%%~dpI..\condabin\conda.bat"
for %%I in (conda.bat) do if not defined CONDA_BAT set "CONDA_BAT=%%~$PATH:I"
for %%R in ("%USERPROFILE%" "%ProgramData%" "D:") do (
    for %%N in (miniconda3 anaconda3 miniforge3 Anaconda Miniconda) do (
        if not defined CONDA_BAT if exist "%%~R\%%N\condabin\conda.bat" set "CONDA_BAT=%%~R\%%N\condabin\conda.bat"
    )
)
if not defined CONDA_BAT (
    echo Conda not found. Run this script from Anaconda Prompt.
    exit /b 1
)
if /i "%~1"=="setup" (
    call "%CONDA_BAT%" activate RealRun >nul 2>&1
    if errorlevel 1 call "%CONDA_BAT%" create -y -n RealRun python=3.11 pip
    if errorlevel 1 exit /b 1
)
call "%CONDA_BAT%" activate RealRun || exit /b 1
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 11))" || (
    echo RealRun requires Python 3.11. Run conda install -n RealRun python=3.11 pip
    exit /b 1
)
exit /b 0
