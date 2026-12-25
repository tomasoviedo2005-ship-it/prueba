@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   Night Scent Import - Actualizar Precios
echo   Fuente: gianitechimport.com (Mayorista x5)
echo ============================================
echo.
python actualizar_precios.py
echo.
pause
