#!/usr/bin/env bash
# demostracion en linux, por ejemplo en el jetson, levanta el supervisor en segundo plano y abre el navegador normal
# usa siempre data/videos/demo_aves_v2.mp4 y 10 s por ficha, aunque haya un origen guardado o la variable DEXSERVATORIO_VIDEO_SOURCE
# si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se abre el navegador
# para cerrar todo, ./detener_demo.sh
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=".venv/bin/python"

falla() {
    echo "$1"
    exit 1
}

[ -x "$PY" ] || falla "Falta el entorno virtual. Ejecute primero ./instalar_requisitos_linux.sh en un PC o ./instalar_requisitos_jetson.sh en un Jetson"
# la version de python se revisa antes de todo, con un mensaje de una linea si no sirve
# un .venv copiado de otro equipo tampoco arranca, en ese caso se dice que hacer
"$PY" -m scripts.revisar_python || falla "El .venv no funciona en este equipo. Cambiele el nombre o borrelo y ejecute de nuevo el instalador"
COPIAR="Copie de nuevo la carpeta completa del paquete."
[ -f "models/modelo_aves_humedal.pt" ] || falla "Falta el modelo en models/modelo_aves_humedal.pt. $COPIAR"
[ -f "data/videos/demo_aves_v2.mp4" ] || falla "Falta el video de prueba data/videos/demo_aves_v2.mp4. $COPIAR"
[ -f "frontend/dist/index.html" ] || falla "Falta la interfaz compilada en frontend/dist. $COPIAR"

# la base y el puerto salen de config/settings.py, no estan escritos aqui
"$PY" -c "import sys; from config import settings; sys.exit(0 if settings.DB_PATH.is_file() else 1)" \
    || falla "Falta la base de datos. Ejecute de nuevo el instalador, que la crea"
PORT="$("$PY" -c "from config import settings; print(settings.PORT)")" || falla "No se pudo leer el puerto desde config/settings.py"
URL="http://127.0.0.1:${PORT}/"

responde() {
    "$PY" -c "import urllib.request; urllib.request.urlopen('${URL}api/salud', timeout=2)" >/dev/null 2>&1
}

# el puerto puede estar libre, usado por este programa (codigo 3) u ocupado por otro (codigo 1, con el mensaje)
"$PY" -m scripts.revisar_arranque puerto
ESTADO=$?
if [ "$ESTADO" = "4" ]; then
    # ya hay otra demostracion arrancando, el mensaje lo mostro revisar_arranque
    exit 0
elif [ "$ESTADO" = "3" ]; then
    :
elif [ "$ESTADO" != "0" ]; then
    exit 1
else
    # el video es siempre el de prueba, la variable se pisa y el supervisor ignora el origen guardado
    export DEXSERVATORIO_VIDEO_SOURCE="data/videos/demo_aves_v2.mp4"
    export DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO=1
    # en la demostracion cada ficha dura 10 s, asi las 6 aves alcanzan a salir en un pase del video
    export DEXSERVATORIO_ROTACION=10
    echo "Origen del video: data/videos/demo_aves_v2.mp4"
    echo "Tiempo por ficha: 10 s"
    echo "Iniciando el supervisor..."
    # setsid lo deja en su propia sesion, asi sigue corriendo al cerrar la terminal, lo que escribe queda en su log
    setsid "$PY" -m scripts.supervisor >/dev/null 2>&1 </dev/null &
    echo "Esperando al servidor, hasta 90 intentos..."
    for _ in $(seq 1 90); do
        responde && break
        sleep 1
    done
    if ! responde; then
        echo "El servidor no respondio a tiempo."
        "$PY" -m scripts.revisar_arranque causa
        # se cierra el supervisor para no dejarlo reintentando en segundo plano
        ./detener_demo.sh >/dev/null 2>&1
        falla "Se cerro el supervisor para no dejar procesos en segundo plano."
    fi
fi

if [ -n "${DEXSERVATORIO_SIN_NAVEGADOR:-}" ]; then
    echo "Servidor listo en ${URL} y no se abre el navegador"
    exit 0
fi
echo "Servidor listo. Abriendo el navegador..."
xdg-open "$URL" >/dev/null 2>&1 &
exit 0
