@echo off
setlocal EnableExtensions

rem igual que iniciar_demo.bat, con el mismo video y el mismo tiempo por ficha, pero el servidor escucha en la red local
rem para abrir la interfaz desde un telefono. Solo este archivo activa el modo red, nunca es el valor por defecto.
rem ATENCION: expone el video y la API a toda la red local, sin contrasena. Usar solo en una red de confianza.
rem Para cerrar todo: detener_demo.bat
rem Si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se abre el navegador ni se espera una tecla al fallar.

for %%I in ("%~dp0.") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Falta el entorno virtual. Ejecute primero instalar_requisitos.bat
    goto :fail
)

set "APP_PORT="
for /f "usebackq delims=" %%P in (`.venv\Scripts\python.exe -c "from config import settings; print(settings.PORT)"`) do set "APP_PORT=%%P"
if not defined APP_PORT (
    echo No se pudo leer el puerto desde config\settings.py
    goto :fail
)

echo ============================================================
echo  MODO RED: el servidor va a escuchar en la red local.
echo  Cualquier equipo de esa red podra ver el video y la API
echo  sin contrasena. Use solo una red de confianza.
echo  La primera vez, Windows puede pedir permiso en el firewall
echo  para Python. Acepte solo en redes privadas.
echo ============================================================
echo.

set "DEXSERVATORIO_RED=1"
call "%~dp0iniciar_demo.bat"
if errorlevel 1 (
    popd
    exit /b 1
)

echo.
set "FOUND=0"
for /f "usebackq delims=" %%A in (`.venv\Scripts\python.exe -m scripts.ip_local`) do (
    curl.exe -s -o nul --connect-timeout 1 --max-time 2 "http://%%A:%APP_PORT%/api/salud" >nul 2>&1
    if not errorlevel 1 (
        echo Abra esto en el telefono, conectado a la misma red: http://%%A:%APP_PORT%
        set "FOUND=1"
    )
)
if "%FOUND%"=="0" (
    echo No se pudo comprobar la direccion del PC en la red.
    echo Si el servidor ya estaba corriendo solo en este PC, ejecute detener_demo.bat y abra este archivo de nuevo.
    echo Tambien revise que el PC este conectado a la red y que el firewall permita Python.
)

popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 0

:fail
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 1
