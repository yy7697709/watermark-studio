@echo off
setlocal EnableExtensions
set "HERE=%~dp0"
set "PY="

if defined WM_PY set "PY=%WM_PY%"
if defined PY goto run

set "BUNDLED=C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if exist "%BUNDLED%" set "PY=%BUNDLED%"
if defined PY goto run

where py >nul 2>nul
if not errorlevel 1 (
  py -c "import sys" >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if defined PY goto run

where python >nul 2>nul
if not errorlevel 1 (
  python -c "import sys" >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if defined PY goto run

echo.
echo  [X] Python not found - only the Microsoft Store stub is on PATH.
echo      Install Python 3, or set WM_PY to the full path of python.exe.
echo.
pause
exit /b 1

:run
"%PY%" "%HERE%wm_batch.py" --pause --burn %*
if errorlevel 1 (
  echo.
  echo  [X] Something failed - the message is above this line.
  pause
)
exit /b 0