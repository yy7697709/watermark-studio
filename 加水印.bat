@echo off
setlocal EnableExtensions
set "HERE=%~dp0"
set "PY="

rem --- 1) explicit override (set WM_PY to a python.exe path) ---
if defined WM_PY set "PY=%WM_PY%"
if defined PY goto run

rem --- 2) bundled runtime used by this workstation ---
set "BUNDLED=C:\Users\yy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if exist "%BUNDLED%" set "PY=%BUNDLED%"
if defined PY goto run

rem --- 3) py launcher (python.exe on PATH is often the Microsoft Store stub) ---
where py >nul 2>nul
if not errorlevel 1 (
  py -c "import sys" >nul 2>nul
  if not errorlevel 1 set "PY=py"
)
if defined PY goto run

rem --- 4) a real python on PATH ---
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
"%PY%" "%HERE%wm_batch.py" --pause %*
if errorlevel 1 (
  echo.
  echo  [X] Something failed - the message is above this line.
  pause
)
exit /b 0