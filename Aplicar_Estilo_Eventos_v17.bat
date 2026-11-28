@echo off
setlocal
cd /d "%~dp0"
if not exist "ui\main.ui" (
  echo ERROR: Este archivo debe estar dentro de Proyecto-Pemexxx, junto a main.py.
  pause
  exit /b 1
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m scripts.aplicar_estilo_eventos_v17
) else (
  py -m scripts.aplicar_estilo_eventos_v17
)
if errorlevel 1 (
  echo.
  echo No se modifico el proyecto. Revisa el mensaje anterior.
) else (
  echo.
  echo Puedes abrir main.py desde VS Code para revisar el resultado.
)
pause
