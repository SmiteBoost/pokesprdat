@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo PXG - Descriptografar recursos genericos
echo ==========================================
if "%~1"=="" (
  set /p "CLIENT_DIR=Arraste a pasta do cliente para ca e pressione Enter: "
) else (
  set "CLIENT_DIR=%~1"
)
if not defined CLIENT_DIR (
  echo Nenhuma pasta informada.
  pause
  exit /b 2
)
set "CLIENT_DIR=%CLIENT_DIR:"=%"
py -3 pxg_decrypt_client_folder.py "%CLIENT_DIR%" --include-modules -o "%CLIENT_DIR%_decrypted"
if errorlevel 1 (
  echo.
  echo O processamento terminou com falhas. Consulte decrypt_report.json.
) else (
  echo.
  echo Recursos genericos descriptografados e validados.
)
pause
