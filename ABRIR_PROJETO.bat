@echo off
setlocal
title PXG - Painel do projeto

set "PAINEL=%~dp0docs\PAINEL_DO_PROJETO.html"

if not exist "%PAINEL%" (
  echo ERRO: painel nao encontrado:
  echo "%PAINEL%"
  echo.
  echo Atualize ou baixe novamente o repositorio.
  pause
  exit /b 1
)

start "" "%PAINEL%"
exit /b 0
