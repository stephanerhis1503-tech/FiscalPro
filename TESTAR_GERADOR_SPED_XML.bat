@echo off
setlocal
cd /d "%~dp0"
echo ===============================================
echo FISCALPRO - GERADOR SPED POR XML (TESTE ISOLADO)
echo ===============================================
echo Nao altera a instalacao atual nem gera SPED TXT.
echo.
where py >nul 2>&1
if not errorlevel 1 (
  py -3 tools\abrir_gerador_sped_xml_teste.py
) else (
  where python >nul 2>&1
  if errorlevel 1 (
    echo Python 3 nao encontrado. Instale Python e tente novamente.
    pause
    exit /b 1
  )
  python tools\abrir_gerador_sped_xml_teste.py
)
if errorlevel 1 (
  echo.
  echo Nao foi possivel abrir o gerador. Copie o erro desta tela.
)
pause
endlocal
