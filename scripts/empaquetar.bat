@echo off
setlocal EnableExtensions

rem Genera una carpeta lista para llevar a otro PC: sin .git, sin node_modules, sin pruebas y sin respaldos.
rem incluye la interfaz ya compilada (frontend\dist), el modelo, los videos demo_aves_desfile.mp4 y demo_aves_v2.mp4, sus creditos y una base limpia
rem con las 6 especies y sin avistamientos. En el otro PC no hace falta Node.js, solo Python 3.12.
rem Los 6 .bat de uso diario (instalar_requisitos, su atajo instalar_requisitos_cpu, iniciar_demo, iniciar_red, detener_demo y limpiar_demo) van en la raiz del paquete.
rem No lleva instalar_tarea.ps1 ni quitar_tarea.ps1, que son de la instalacion final.
rem Uso: scripts\empaquetar.bat [carpeta de destino]
rem sin destino usa Dexservatorio_paquete_windows, junto a la carpeta del proyecto, distinto del de linux, no borra ni pisa nada, si el destino existe se detiene
rem Si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se espera una tecla al terminar.

for %%I in ("%~dp0..") do set "ROOT_DIR=%%~fI"
pushd "%ROOT_DIR%" || exit /b 1

set "DEST=%~1"
if "%DEST%"=="" for %%I in ("%ROOT_DIR%\..") do set "DEST=%%~fI\Dexservatorio_paquete_windows"

if not exist ".venv\Scripts\python.exe" (
    echo Falta el entorno virtual. Se usa para crear la base limpia.
    goto :fail
)
if not exist "models\modelo_aves_humedal.pt" (
    echo Falta models\modelo_aves_humedal.pt
    goto :fail
)
if not exist "data\videos\demo_aves_desfile.mp4" (
    echo Falta data\videos\demo_aves_desfile.mp4
    goto :fail
)
if not exist "data\videos\demo_aves_v2.mp4" (
    echo Falta data\videos\demo_aves_v2.mp4
    goto :fail
)
if not exist "data\videos\CREDITOS.md" (
    echo Falta data\videos\CREDITOS.md, los clips y las fotos exigen citar a sus autores
    goto :fail
)
if not exist "frontend\dist\index.html" (
    echo Falta la interfaz compilada en frontend\dist. Compilela con npm run build dentro de frontend.
    goto :fail
)
if exist "%DEST%" (
    echo El destino ya existe: %DEST%
    echo Elija otro con scripts\empaquetar.bat "otra carpeta" o cambiele el nombre a la existente. No se borra nada.
    goto :fail
)

echo Creando el paquete en %DEST%
mkdir "%DEST%" || goto :fail

rem Codigo, configuracion y documentacion, sin archivos de compilacion de Python
for %%D in (backend config docs) do (
    robocopy "%%D" "%DEST%\%%D" /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP >nul
    if errorlevel 8 goto :fail
)

rem Scripts internos, sin los de la instalacion final (tarea de Windows) ni este mismo empaquetador
rem tampoco lleva scripts\linux, que son del paquete para Linux
robocopy "scripts" "%DEST%\scripts" /E /XD __pycache__ linux /XF *.pyc instalar_tarea.ps1 quitar_tarea.ps1 empaquetar.bat /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :fail

rem Los .bat que se usan con doble clic van en la raiz del paquete
for %%B in (instalar_requisitos instalar_requisitos_cpu iniciar_demo iniciar_red detener_demo limpiar_demo) do (
    copy /y "%%B.bat" "%DEST%\" >nul || goto :fail
)

rem Solo la interfaz ya compilada, sin codigo fuente ni node_modules
robocopy "frontend\dist" "%DEST%\frontend\dist" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :fail

rem Datos justos: semilla, clases del modelo y el video de prueba. La base se crea limpia mas abajo
mkdir "%DEST%\data\videos" || goto :fail
copy /y "data\semilla_especies.json" "%DEST%\data\" >nul || goto :fail
copy /y "data\clases_modelo.json" "%DEST%\data\" >nul || goto :fail
copy /y "data\videos\demo_aves_desfile.mp4" "%DEST%\data\videos\" >nul || goto :fail
copy /y "data\videos\demo_aves_v2.mp4" "%DEST%\data\videos\" >nul || goto :fail
copy /y "data\videos\CREDITOS.md" "%DEST%\data\videos\" >nul || goto :fail

mkdir "%DEST%\models" || goto :fail
copy /y "models\modelo_aves_humedal.pt" "%DEST%\models\" >nul || goto :fail

copy /y "requirements.txt" "%DEST%\" >nul || goto :fail
copy /y "README.md" "%DEST%\" >nul || goto :fail

rem Base limpia: se crea desde la semilla, nunca se copia la base de trabajo
set "DEXSERVATORIO_BD=%DEST%\data\dexservatorio.db"
".venv\Scripts\python.exe" -m scripts.cargar_semilla
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -c "import sqlite3, sys, os; c = sqlite3.connect(os.environ['DEXSERVATORIO_BD']); e = c.execute('SELECT COUNT(*) FROM especie').fetchone()[0]; a = c.execute('SELECT COUNT(*) FROM avistamiento_log').fetchone()[0]; c.close(); print(f'Base limpia: {e} especies y {a} avistamientos'); sys.exit(0 if (e, a) == (6, 0) else 1)"
if errorlevel 1 (
    echo La base del paquete no quedo con 6 especies y 0 avistamientos.
    goto :fail
)
set "DEXSERVATORIO_BD="

> "%DEST%\LEEME.txt" echo Dexservatorio. Para llevar a otro PC con Windows 11 y Python 3.12.
>> "%DEST%\LEEME.txt" echo 1. Doble clic en instalar_requisitos.bat ^(necesita internet, una sola vez^). Elige solo entre GPU NVIDIA y CPU.
>> "%DEST%\LEEME.txt" echo 2. Doble clic en iniciar_demo.bat. Para cerrar: detener_demo.bat.
>> "%DEST%\LEEME.txt" echo Para verlo desde un telefono en la misma red: iniciar_red.bat ^(lea la advertencia que muestra^).
>> "%DEST%\LEEME.txt" echo Para borrar lo que el programa dejo fuera de su carpeta: limpiar_demo.bat ^(muestra la lista y pide confirmacion^).
>> "%DEST%\LEEME.txt" echo No hace falta Node.js. Mas detalles en docs\instalacion.md.

echo.
echo Paquete listo en %DEST%
echo Copie esa carpeta completa al otro PC.
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 0

:fail
set "DEXSERVATORIO_BD="
echo.
echo El empaquetado se detuvo por un error. Lo creado en %DEST% queda tal cual, revisalo o cambiale el nombre.
popd
if not defined DEXSERVATORIO_SIN_NAVEGADOR pause
exit /b 1
