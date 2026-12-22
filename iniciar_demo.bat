@echo off
setlocal EnableExtensions

rem Demostracion: levanta el supervisor sin ventana y abre el navegador normal, sin modo quiosco.
rem usa siempre data\videos\demo_aves_desfile.mp4, aunque haya un origen guardado o la variable DEXSERVATORIO_VIDEO_SOURCE
rem con DEXSERVATORIO_DEMO_ESCENA=actual usa data\videos\demo_aves_v2.mp4 y con movimiento data\videos\demo_aves_movimiento.mp4
rem y fija el tiempo por ficha en 10 s con DEXSERVATORIO_ROTACION, solo en este archivo
rem No pide datos. Para cerrar todo: detener_demo.bat
rem Si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se abre el navegador ni se espera una tecla al fallar.

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

if not exist ".venv\Scripts\pythonw.exe" (
    echo Falta el entorno virtual. Ejecute primero instalar_requisitos.bat
    goto :fail
)
rem la version de python se revisa antes de todo, con un mensaje de una linea si no sirve
rem un .venv copiado de otro pc tampoco arranca, en ese caso se dice que hacer
".venv\Scripts\python.exe" -m scripts.revisar_python
if errorlevel 1 (
    echo El .venv no funciona en este PC. Cambiele el nombre o borrelo y ejecute instalar_requisitos.bat
    goto :fail
)
if not exist "models\modelo_aves_humedal.pt" (
    echo Falta el modelo en models\modelo_aves_humedal.pt. Copie de nuevo la carpeta completa del paquete.
    goto :fail
)
rem el video sale de config\settings.py segun DEXSERVATORIO_DEMO_ESCENA, sin la variable es demo_aves_desfile.mp4
set "DEMO_VIDEO="
for /f "usebackq delims=" %%V in (`.venv\Scripts\python.exe -m scripts.video_demo`) do set "DEMO_VIDEO=%%V"
if not defined DEMO_VIDEO (
    echo Revise DEXSERVATORIO_DEMO_ESCENA, solo puede ser desfile, actual o movimiento.
    goto :fail
)
if not exist "%DEMO_VIDEO%" (
    echo Falta el video de prueba %DEMO_VIDEO%. Copie de nuevo la carpeta completa del paquete.
    goto :fail
)
if not exist "frontend\dist\index.html" (
    echo Falta la interfaz compilada en frontend\dist. Copie de nuevo la carpeta completa del paquete.
    goto :fail
)
where curl.exe >nul 2>&1
if errorlevel 1 (
    echo No se encontro curl.exe, que viene con Windows 10 desde la version 1803 y con Windows 11. Actualice Windows.
    goto :fail
)

rem El puerto sale de config\settings.py, no esta escrito aqui
set "APP_PORT="
for /f "usebackq delims=" %%P in (`.venv\Scripts\python.exe -c "from config import settings; print(settings.PORT)"`) do set "APP_PORT=%%P"
if not defined APP_PORT (
    echo No se pudo leer el puerto desde config\settings.py
    goto :fail
)

rem La base tambien sale de config\settings.py, porque DEXSERVATORIO_BD puede cambiar su ruta
.venv\Scripts\python.exe -c "import sys; from config import settings; sys.exit(0 if settings.DB_PATH.is_file() else 1)"
if errorlevel 1 (
    echo Falta la base de datos. Ejecute instalar_requisitos.bat, que la crea.
    goto :fail
)

rem el puerto puede estar libre, usado por este programa (codigo 3) u ocupado por otro (codigo 1, con el mensaje)
rem con codigo 4 ya hay otra demostracion arrancando, no se inicia otra
".venv\Scripts\python.exe" -m scripts.revisar_arranque puerto
if errorlevel 4 goto :already
if errorlevel 3 goto :open
if errorlevel 1 goto :fail

rem El video es siempre el de prueba: la variable se pisa y el supervisor ignora el origen guardado
set "DEXSERVATORIO_VIDEO_SOURCE=%DEMO_VIDEO%"
set "DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO=1"
rem en la demostracion cada ficha dura 10 s, asi las 6 aves alcanzan a salir en un pase del video
set "DEXSERVATORIO_ROTACION=10"
echo Origen del video: %DEMO_VIDEO%
echo Tiempo por ficha: 10 s

echo Iniciando el supervisor...
start "" ".venv\Scripts\pythonw.exe" -m scripts.supervisor

echo Esperando al servidor, hasta 90 intentos...
for /l %%i in (1,1,90) do (
    curl.exe -s -f -o nul --connect-timeout 1 --max-time 2 "http://127.0.0.1:%APP_PORT%/api/salud" >nul 2>&1
    if not errorlevel 1 goto :open
    ping -n 2 127.0.0.1 >nul
)
echo El servidor no respondio a tiempo.
".venv\Scripts\python.exe" -m scripts.revisar_arranque causa
rem se cierra el supervisor para no dejarlo reintentando en segundo plano
call "%~dp0detener_demo.bat" >nul 2>&1
echo Se cerro el supervisor para no dejar procesos en segundo plano.
goto :fail

:already
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 0

:open
if defined DEXSERVATORIO_SIN_NAVEGADOR (
    echo Servidor listo en http://127.0.0.1:%APP_PORT%/ y no se abre el navegador
    goto :end
)
echo Servidor listo. Abriendo el navegador...
start "" "http://127.0.0.1:%APP_PORT%/"

:end
popd
exit /b 0

:fail
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 1
