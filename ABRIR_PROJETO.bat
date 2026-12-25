@echo off
setlocal
title PXG - Abrir projeto
:menu
cls
echo ==========================================
echo          PXG - PAINEL DO PROJETO
echo ==========================================
echo.
echo  [1] Abrir painel do projeto no navegador
echo  [2] Abrir pasta do repositorio
echo  [3] Abrir pasta Saidas
echo  [4] Abrir status atual
echo  [5] Abrir README
echo  [0] Sair
echo.
choice /c 123450 /n /m "Selecione uma opcao: "
if errorlevel 6 goto end
if errorlevel 5 goto readme
if errorlevel 4 goto status
if errorlevel 3 goto outputs
if errorlevel 2 goto folder
if errorlevel 1 goto dashboard

:dashboard
start "" "%~dp0docs\PAINEL_DO_PROJETO.html"
goto menu

:folder
start "" explorer.exe "%~dp0"
goto menu

:outputs
if not exist "%~dp0Saidas" (
  echo Pasta Saidas nao encontrada.
  pause
  goto menu
)
start "" explorer.exe "%~dp0Saidas"
goto menu

:status
if not exist "%~dp0Saidas\REVERSE_ENGINEERING_STATUS.md" (
  echo Arquivo de status nao encontrado.
  pause
  goto menu
)
start "" "%~dp0Saidas\REVERSE_ENGINEERING_STATUS.md"
goto menu

:readme
start "" "%~dp0README.md"
goto menu

:end
endlocal
