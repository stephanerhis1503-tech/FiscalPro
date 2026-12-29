@echo off
setlocal EnableExtensions
chcp 65001 >nul
title FiscalPro - Auditoria PR35 - TESTE ISOLADO

set "ORIGEM=%LOCALAPPDATA%\FiscalPro"
set "COPIA=%LOCALAPPDATA%\FiscalPro_TESTE_AUDITORIA_PR35"
set "EXEC=%~dp0FiscalPro_Auditoria_PR35\FiscalPro_Auditoria_PR35.exe"

if not exist "%EXEC%" (
  echo ERRO: Executavel de teste nao encontrado.
  echo Extraia todo o ZIP antes de executar este BAT.
  pause
  exit /b 2
)

tasklist /FI "IMAGENAME eq FiscalPro.exe" | find /I "FiscalPro.exe" >nul
if not errorlevel 1 (
  echo Feche o FiscalPro instalado antes do teste.
  pause
  exit /b 2
)

if not exist "%COPIA%\fiscalpro.db" (
  if not exist "%ORIGEM%\fiscalpro.db" (
    echo Banco fiscal original nao encontrado em:
    echo %ORIGEM%\fiscalpro.db
    echo Nenhum arquivo foi alterado. Confira a instalacao.
    pause
    exit /b 3
  )
  echo Criando copia ISOLADA dos dados para o teste...
  robocopy "%ORIGEM%" "%COPIA%" /E /R:1 /W:1 /XD "%ORIGEM%\backups" "%ORIGEM%\logs" >nul
  if errorlevel 8 (
    echo ERRO: Falha ao copiar dados. Original preservado.
    pause
    exit /b 4
  )
)

set "FISCALPRO_DATA_DIR=%COPIA%"
echo.
echo ===================================================
echo FISCALPRO PR35 - AUDITORIA - AMBIENTE DE TESTE
echo Dados usados: %COPIA%
echo ===================================================
echo.
echo Nao emita, transmita ou altere dados fiscais reais.
echo Use somente SPED Inteligente e Auditoria Tributaria.
echo Importe copias do SPED TXT e dos XMLs de novembro.
echo Confira CEST, MVA e itens em REVISAR; exporte o Excel.
echo Nao aprove/salve regras de producao neste teste.
echo.
"%EXEC%"
if errorlevel 1 (
  echo O aplicativo de teste terminou com erro.
  pause
)
endlocal
