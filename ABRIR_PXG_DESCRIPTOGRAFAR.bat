@echo off
setlocal
cd /d "%~dp0"
title PXG - Descriptografar recursos

where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if not errorlevel 1 goto use_python

echo Python 3.10 ou superior nao foi encontrado.
echo Instale Python com a opcao Tcl/Tk habilitada e tente novamente.
pause
exit /b 1

:use_py
py -3 -c "import tkinter, zlib" >nul 2>nul
if errorlevel 1 goto missing_tk
py -3 pxg_decrypt_gui.py
if errorlevel 1 goto launch_error
exit /b 0

:use_python
python -c "import tkinter, zlib" >nul 2>nul
if errorlevel 1 goto missing_tk
python pxg_decrypt_gui.py
if errorlevel 1 goto launch_error
exit /b 0

:missing_tk
echo O Python encontrado nao possui Tkinter.
echo Reinstale o Python marcando Tcl/Tk and IDLE.
pause
exit /b 1

:launch_error
echo.
echo A interface terminou com erro. Verifique a instalacao do Python.
pause
exit /b 1