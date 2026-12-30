@echo off
setlocal EnableExtensions
chcp 65001 >nul
title FiscalPro - Auditoria PR37 - TESTE ISOLADO

set "ORIGEM=%LOCALAPPDATA%\FiscalPro"
set "COPIA=%LOCALAPPDATA%\FiscalPro_TESTE_AUDITORIA_PR37"
set "EXEC=%~dp0FiscalPro_Auditoria_PR37\FiscalPro_Auditoria_PR37.exe"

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
echo FISCALPRO PR37 - AUDITORIA - AMBIENTE DE TESTE
echo Dados usados: %COPIA%
echo ===================================================
echo.
echo Nao emita, transmita ou altere dados fiscais reais.
echo Use somente Consulta Tributaria e Auditoria.
echo Teste NCM 85365090 com a descricao CHAVE DE LUZ TITAN150 FAN150.
echo Confira PIS/COFINS, EX TIPI e CEST; nao aplique as sugestoes.
echo Nao aprove/salve regras de producao neste teste.
echo.
"%EXEC%"
if errorlevel 1 (
  echo O aplicativo de teste terminou com erro.
  pause
)
endlocal
