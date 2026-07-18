@echo off
title GEO-SEO Radar - Panel de captacion local (SEO + GEO)
cd /d "%~dp0herramienta"
echo.
echo   Iniciando GEO-SEO Radar...
echo   (se abrira solo en tu navegador; deja esta ventana abierta)
echo.
where py >nul 2>nul
if %errorlevel%==0 (
  py panel.py
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python panel.py
  ) else (
    echo   ERROR: No se encontro Python. Instalalo desde https://www.python.org/downloads/
    echo   marcando la casilla "Add Python to PATH" y vuelve a intentarlo.
  )
)
pause
