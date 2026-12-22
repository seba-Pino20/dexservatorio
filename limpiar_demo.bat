@echo off
setlocal EnableExtensions

rem muestra lo que el programa dejo fuera de su carpeta en windows y, si se confirma escribiendo SI, lo borra de forma definitiva
rem carpeta de datos, carpetas temporales del instalador y cache de pytorch en la carpeta temporal
rem la cache de pip es opcional y se pregunta aparte, lo compartido con otros programas solo se avisa
rem no toca la carpeta del programa (.venv, base, modelo) ni la instalacion de python
rem uso: limpiar_demo.bat [/probar], con /probar solo muestra la lista
rem si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se espera una tecla al terminar

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

set "OPTIONS="
if /i "%~1"=="/probar" set "OPTIONS=--probar"
if not "%~1"=="" if not defined OPTIONS (
    echo Uso: limpiar_demo.bat [/probar]
    goto :fail
)

rem usa el python del .venv y, si ya no esta, el python del sistema
set "PY_CMD="
if exist ".venv\Scripts\python.exe" (
    set PY_CMD=".venv\Scripts\python.exe"
) else (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)
if not defined PY_CMD (
    echo No se encontro Python. Hace falta el .venv del programa o Python instalado con el lanzador py.
    goto :fail
)

%PY_CMD% -m scripts.limpiar_demo %OPTIONS%
if errorlevel 1 goto :fail

popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 0

:fail
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 1
