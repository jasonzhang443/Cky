@echo off
setlocal
cd /d "%~dp0"
set "MODULE=cky"
if /i "%~1"=="check" set "MODULE=cky.check"
set "UV=%USERPROFILE%\.local\bin\uv.exe"
where uv >nul 2>nul && set "UV=uv"
if not "%UV%"=="uv" if not exist "%UV%" (
  echo Cky needs uv, a small tool that sets up Python for it. Installing it from astral.sh...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" || goto failed
)
if not exist ".venv\ready-0.37.0" (
  echo First start: downloading what Cky needs. This can take a few minutes.
  "%UV%" venv --quiet --allow-existing --python 3.12 .venv || goto failed
  "%UV%" pip install --python .venv\Scripts\python.exe -r requirements-windows.txt || goto failed
  type nul > ".venv\ready-0.37.0"
)
if "%MODULE%"=="cky" (
  start "" ".venv\Scripts\pythonw.exe" -m cky
  exit /b 0
)
".venv\Scripts\python.exe" -m %MODULE%
pause
exit /b 0
:failed
echo.
echo Setup did not finish. The lines above say why.
pause
exit /b 1
