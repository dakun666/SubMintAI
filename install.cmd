@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "installer=%~dp0install.py"
if exist "%~dp0.submint\bin\" goto incompatible
if exist "%~dp0.submint\Scripts\python.exe" (
    "%~dp0.submint\Scripts\python.exe" "%installer%" %*
    goto done
)
if exist "%~dp0.submint\pyvenv.cfg" goto incompatible
for %%V in (3.11 3.12 3.10) do (
    py -%%V -c "import sys,sysconfig; sys.exit(sysconfig.get_platform() != 'win-amd64')" >nul 2>&1 && (
        py -%%V "%installer%" %*
        goto done
    )
)
python -c "import sys,sysconfig; sys.exit(sysconfig.get_platform() != 'win-amd64' or sys.version_info[:2] not in ((3,10),(3,11),(3,12)))" >nul 2>&1 && (
    python "%installer%" %*
    goto done
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap.ps1" %*
:done
exit /b %errorlevel%
:incompatible
echo Incompatible .submint environment. Use a separate checkout for each platform. 1>&2
exit /b 1
