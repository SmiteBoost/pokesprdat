@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo PXG - Descriptografia e catalogo de sprites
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
set "DECRYPTED_DIR=%CLIENT_DIR%_decrypted"
set "CATALOG_DIR=%CLIENT_DIR%_sprite_catalog"

py -3 pxg_decrypt_client_folder.py "%CLIENT_DIR%" --include-modules -o "%DECRYPTED_DIR%"
if errorlevel 1 goto :failed
py -3 pxg_decrypt_sprite_shards.py "%CLIENT_DIR%" -o "%DECRYPTED_DIR%"
if errorlevel 1 goto :failed

if exist "Saidas\pxg_kidx_all_shards_analysis\all_shards_mapping.csv" (
  py -3 pxg_build_sprite_catalog.py "%DECRYPTED_DIR%" --kidx-map "Saidas\pxg_kidx_all_shards_analysis\all_shards_mapping.csv" -o "%CATALOG_DIR%"
) else (
  py -3 pxg_build_sprite_catalog.py "%DECRYPTED_DIR%" -o "%CATALOG_DIR%"
)
if errorlevel 1 goto :failed

echo.
echo Processo concluido.
echo Recursos descriptografados: %DECRYPTED_DIR%
echo Catalogo RGBA/SQLite: %CATALOG_DIR%
pause
exit /b 0

:failed
echo.
echo O processo terminou com falha. Consulte os relatorios JSON gerados.
pause
exit /b 1
