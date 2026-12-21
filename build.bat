@echo off
REM ============================================================
REM  Gera a versao portatil do sistema (pasta + .zip)
REM  Requer Python 3.11 ou 3.12 instalado (com "Add to PATH").
REM  Resultado: dist\Consultorio\Consultorio.exe
REM             dist\Consultorio_vX.Y.Z.zip
REM ============================================================
setlocal
cd /d "%~dp0"

if not exist .venv (
    echo Criando ambiente virtual...
    python -m venv .venv || goto :erro
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
pip install -r requirements.txt || goto :erro

echo Rodando testes...
python tests\test_backend.py || goto :erro
python tests\test_atualizacao.py || goto :erro
python tests\test_instalador.py || goto :erro

for /f "tokens=2 delims==" %%v in ('findstr /b "VERSAO" app\version.py') do set VERSAO=%%~v
set VERSAO=%VERSAO: =%
set VERSAO=%VERSAO:"=%

python tools\preparar_ui.py || goto :erro

echo Gerando executavel da versao %VERSAO%...
pyinstaller --noconfirm --clean --windowed --onedir ^
    --name Consultorio ^
    --add-data "build_ui\ui;ui" ^
    --exclude-module tkinter ^
    main.py || goto :erro

powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\Consultorio' -DestinationPath 'dist\Consultorio_v%VERSAO%.zip'" || goto :erro
powershell -NoProfile -Command "$h=(Get-FileHash 'dist\Consultorio_v%VERSAO%.zip' -Algorithm SHA256).Hash.ToLower(); Set-Content -Encoding ascii -NoNewline -Path 'dist\Consultorio_v%VERSAO%.zip.sha256' -Value ($h + '  Consultorio_v%VERSAO%.zip')" || goto :erro

echo.
echo Pronto!  dist\Consultorio\Consultorio.exe
echo          dist\Consultorio_v%VERSAO%.zip  (+ .sha256)
goto :eof

:erro
echo.
echo *** Falhou. Veja as mensagens acima. ***
exit /b 1
