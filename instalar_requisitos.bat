@echo off
setlocal EnableExtensions

rem crea el entorno virtual .venv e instala lo necesario para ejecutar el programa
rem elige solo entre pytorch para gpu o para cpu, segun lo que muestre nvidia-smi y la version de cuda que admite el controlador
rem no instala las dependencias de pruebas ni de desarrollo, ni necesita node.js, la interfaz ya viene compilada
rem uso: instalar_requisitos.bat [ruta de un python.exe] [/cpu o /gpu] [/probar]
rem   sin ruta usa "py -3.12", con una ruta usa ese python, por ejemplo "D:\Python312\python.exe"
rem   /cpu instala la version cpu aunque haya gpu, /gpu se detiene si la gpu no sirve
rem   /probar solo muestra lo que haria, sin crear nada ni descargar nada
rem si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se espera una tecla al terminar

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

set "DRY_RUN=0"
set "PY_EXE="
set "FORCE="
set "PLAN_DIR="

:args
if "%~1"=="" goto :args_done
if /i "%~1"=="/probar" goto :arg_dry
if /i "%~1"=="/cpu" goto :arg_cpu
if /i "%~1"=="/gpu" goto :arg_gpu
if defined PY_EXE goto :usage
set "PY_EXE=%~1"
goto :arg_next
:arg_dry
set "DRY_RUN=1"
goto :arg_next
:arg_cpu
if defined FORCE goto :usage
set "FORCE=cpu"
goto :arg_next
:arg_gpu
if defined FORCE goto :usage
set "FORCE=gpu"
:arg_next
shift
goto :args
:args_done

if not exist "requirements.txt" (
    echo Falta requirements.txt en la carpeta del programa. Copie de nuevo la carpeta completa del paquete.
    goto :fail
)

rem --- que python usar: el que se indique o, si no, py -3.12 ---
if defined PY_EXE goto :py_given
py -3.12 --version >nul 2>&1
if errorlevel 1 goto :py_missing
set "PY_CMD=py -3.12"
goto :py_check

:py_given
if not exist "%PY_EXE%" goto :py_notfound
set PY_CMD="%PY_EXE%"

:py_check
rem la version se revisa antes de todo, scripts.revisar_python da un mensaje de una linea si no sirve (codigo 2)
rem si ni siquiera puede correr, por ejemplo con un python muy antiguo, se usa el mensaje general de :py_range
%PY_CMD% -m scripts.revisar_python
if errorlevel 2 goto :fail
if errorlevel 1 goto :py_range
%PY_CMD% -c "import sys; v=sys.version_info; print('Python {}.{}.{} en {}'.format(v[0], v[1], v[2], sys.executable)); print('AVISO: el programa se probo con Python 3.12. Con esta version no esta probado.') if v[:2] != (3, 12) else None"

rem --- cpu o gpu, internet y .venv, antes de crear o descargar nada ---
set "OPTIONS="
if defined FORCE set "OPTIONS=--forzar %FORCE%"
if "%DRY_RUN%"=="1" (
    %PY_CMD% -m scripts.preparar_instalacion %OPTIONS% --probar
    if errorlevel 1 goto :fail
    popd
    exit /b 0
)
set "PLAN_DIR=%TEMP%\dexservatorio_instalacion_%RANDOM%%RANDOM%"
%PY_CMD% -m scripts.preparar_instalacion %OPTIONS% "%PLAN_DIR%"
if errorlevel 1 goto :fail
call "%PLAN_DIR%\plan.cmd"

echo Se descargaran %DEX_TAMANO% de paquetes.
if not exist ".venv\Scripts\python.exe" (
    echo Creando el entorno virtual .venv...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo No se pudo crear el entorno virtual .venv. Revise que la carpeta no sea de solo lectura y ejecute de nuevo.
        goto :fail
    )
) else (
    echo El entorno virtual .venv ya existe y funciona, se reutiliza.
)

echo Instalando los paquetes comunes...
".venv\Scripts\python.exe" -m pip install --no-deps -r "%PLAN_DIR%\principal.txt"
if errorlevel 1 goto :fail_pip

echo Instalando PyTorch para %DEX_MODO%...
".venv\Scripts\python.exe" -m pip install --no-deps --index-url %DEX_INDICE% -r "%PLAN_DIR%\torch.txt"
if errorlevel 1 goto :fail_pip

if /i "%DEX_MODO%"=="gpu" (
    ".venv\Scripts\python.exe" -m scripts.preparar_instalacion --revisar-gpu
    if errorlevel 1 goto :fail
)

if not exist "data\dexservatorio.db" (
    echo Creando la base de datos con las especies...
    ".venv\Scripts\python.exe" -m scripts.cargar_semilla
    if errorlevel 1 (
        echo No se pudo crear la base de datos. Revise que exista data\semilla_especies.json y ejecute de nuevo.
        goto :fail
    )
)
if not exist "models\modelo_aves_humedal.pt" echo AVISO: falta models\modelo_aves_humedal.pt. Copie de nuevo la carpeta completa del paquete antes de iniciar.
if not exist "data\videos\demo_aves_desfile.mp4" echo AVISO: falta data\videos\demo_aves_desfile.mp4. Copie de nuevo la carpeta completa del paquete antes de la demostracion.

echo.
".venv\Scripts\python.exe" -c "import torch; from backend.inferencia.dispositivo import resolve_device; d=resolve_device(); print('PyTorch:', torch.__version__); print('Dispositivo que usara el programa:', 'CPU' if d=='cpu' else 'GPU')"
call :cleanup
echo.
echo Listo. Para probar: iniciar_demo.bat
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 0

:cleanup
rem solo se borra la carpeta temporal que creo este mismo archivo, con los archivos que deja scripts.preparar_instalacion
if defined PLAN_DIR if exist "%PLAN_DIR%\plan.cmd" (
    del /q "%PLAN_DIR%\principal.txt" "%PLAN_DIR%\torch.txt" "%PLAN_DIR%\plan.cmd" "%PLAN_DIR%\plan.sh" >nul 2>&1
    rd "%PLAN_DIR%" >nul 2>&1
)
exit /b 0

:usage
echo Uso: instalar_requisitos.bat [ruta de un python.exe] [/cpu o /gpu] [/probar]
goto :fail

:py_missing
echo No se encontro Python 3.12 con el lanzador "py -3.12".
echo Opciones:
echo   1. Instalar Python 3.12 desde python.org y volver a ejecutar este archivo.
echo   2. Indicar un python.exe que ya tenga, como argumento:
echo      instalar_requisitos.bat "D:\Python312\python.exe"
echo      Sirve Python 3.11 a 3.14, menos 3.14.1. Esta probado con 3.12. Con 3.13 y 3.14 no esta probado.
echo   3. Sin permisos para instalar, copiar una carpeta de Python 3.12 portatil y usar la opcion 2.
goto :fail

:py_notfound
echo No existe el archivo: %PY_EXE%
echo Revise la ruta. Debe ser la de un python.exe, por ejemplo "D:\Python312\python.exe".
goto :fail

:py_range
echo Ese Python no sirve: el programa necesita Python 3.11 a 3.14 (sin 3.14.1), y esta probado con 3.12.
goto :fail

:fail_pip
echo La instalacion de paquetes fallo. Revise el mensaje de pip de arriba y la conexion a internet, y ejecute de nuevo.

:fail
call :cleanup
echo.
echo El proceso se detuvo por un error.
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 1
