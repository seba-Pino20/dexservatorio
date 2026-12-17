#!/usr/bin/env bash
# forma principal de correr dexservatorio en un nvidia jetson, dentro de docker con la gpu
# detecta el jetpack, elige la imagen oficial de ultralytics que corresponde, crea la imagen del programa si falta y la
# arranca con --runtime nvidia, montando data, models y la carpeta de datos del usuario, donde esta el origen guardado
# uso, desde la carpeta del programa
#   ./iniciar_jetson.sh            programa con la camara guardada, docker lo vuelve a levantar al encender el equipo
#   ./iniciar_jetson.sh --demo     demostracion con data/videos/demo_aves_v2.mp4 y 10 s por ficha
#   ./iniciar_jetson.sh --cpu      sin gpu, mas lento, por si falta algo de lo anterior
#   ./iniciar_jetson.sh --probar   revisa todo y muestra lo que haria, sin arrancar nada
#   ./iniciar_jetson.sh --detener  detiene el programa
#   ./iniciar_jetson.sh --exportar crea el motor de tensorrt dentro del contenedor
#   ./iniciar_jetson.sh --medir    mide los cuadros por segundo dentro del contenedor, 10 minutos
# si esta definida DEXSERVATORIO_SIN_NAVEGADOR no se abre el navegador
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1
RAIZ="$(pwd)"
CONTENEDOR="dexservatorio"
VERSION_ULTRALYTICS="8.4.183"
DATOS="${DEXSERVATORIO_DATOS:-${XDG_DATA_HOME:-$HOME/.local/share}/dexservatorio}"
TEGRA="${NV_TEGRA_RELEASE:-/etc/nv_tegra_release}"

MODO="programa"
CPU=0
PROBAR=0
for ARG in "$@"; do
    case "$ARG" in
        --demo) MODO="demo" ;;
        --cpu) CPU=1 ;;
        --probar) PROBAR=1 ;;
        --detener) MODO="detener" ;;
        --exportar) MODO="exportar" ;;
        --medir) MODO="medir" ;;
        *) echo "Opcion desconocida: $ARG"; exit 1 ;;
    esac
done

falla() {
    echo "$1"
    exit 1
}

if [ "$MODO" = "detener" ]; then
    if docker ps -a --format '{{.Names}}' 2>/dev/null | grep -qx "$CONTENEDOR"; then
        docker stop "$CONTENEDOR" >/dev/null && docker rm "$CONTENEDOR" >/dev/null && echo "Programa detenido."
    else
        echo "El programa no esta corriendo en docker."
    fi
    exit 0
fi

# version de jetpack, primero por jetson linux y si no por el paquete nvidia-jetpack
L4T=""
[ -f "$TEGRA" ] && L4T="$(sed -n 's/^# R\([0-9]*\) (release), REVISION: \([0-9.]*\).*/\1.\2/p' "$TEGRA")"
JETPACK=""
case "$L4T" in
    36.*) JETPACK=6 ;;
    35.*) JETPACK=5 ;;
    32.*) JETPACK=4 ;;
esac
if [ -z "$JETPACK" ] && command -v dpkg-query >/dev/null; then
    JETPACK="$(dpkg-query -W -f='${Version}' nvidia-jetpack 2>/dev/null | cut -c1)"
fi
echo "Jetson Linux: ${L4T:-no encontrado} | JetPack: ${JETPACK:-no encontrado}"

# imagenes oficiales de ultralytics para jetson, fijadas a la version del proyecto
# jetpack 6 es la unica que sirve, las de jetpack 4 y 5 traen python 3.8 y el programa necesita 3.10
case "$JETPACK" in
    6) BASE="ultralytics/ultralytics:${VERSION_ULTRALYTICS}-jetson-jetpack6" ;;
    4 | 5) falla "JetPack $JETPACK no sirve: su imagen trae Python 3.8 y el programa necesita 3.10. Actualice el Jetson a JetPack 6, ver docs/jetson.md" ;;
    *) BASE="" ;;
esac
IMAGEN="dexservatorio-jetson:${VERSION_ULTRALYTICS}-jp6"

# revisiones, cada una dice que falta
FALTA=""
falta() {
    FALTA="${FALTA}  - $1
"
}
DOCKER_OK=0
if ! command -v docker >/dev/null; then
    falta "Docker no esta instalado. Con JetPack 6 se instala con: sudo apt install nvidia-container docker.io"
elif ! docker info >/dev/null 2>&1; then
    falta "Docker esta instalado pero este usuario no lo puede usar. Agreguelo al grupo docker con: sudo usermod -aG docker $USER y vuelva a iniciar sesion"
else
    DOCKER_OK=1
fi
[ -n "$BASE" ] || falta "No se reconoce el JetPack de este equipo (no se encontro $TEGRA ni el paquete nvidia-jetpack)"
if [ "$DOCKER_OK" = "1" ] && [ "$CPU" = "0" ]; then
    docker info --format '{{range $k, $v := .Runtimes}}{{$k}} {{end}}' 2>/dev/null | grep -qw nvidia \
        || falta "Docker no tiene el runtime nvidia, que da la GPU a los contenedores. Se instala con: sudo apt install nvidia-container"
fi
HAY_IMAGEN=0
[ "$DOCKER_OK" = "1" ] && docker image inspect "$IMAGEN" >/dev/null 2>&1 && HAY_IMAGEN=1
if [ "$DOCKER_OK" = "1" ] && [ "$HAY_IMAGEN" = "0" ]; then
    # sin la imagen hay que construirla, y eso necesita internet, salvo que se cargue desde un pendrive
    if ! timeout 5 bash -c '</dev/tcp/pypi.org/443' 2>/dev/null; then
        falta "No hay internet y falta la imagen $IMAGEN. Carguela desde el pendrive con: docker load -i dexservatorio-jetson.tar.gz (ver docs/jetson.md)"
    fi
fi
if [ "$DOCKER_OK" = "1" ] && [ "$HAY_IMAGEN" = "1" ] && [ "$CPU" = "0" ] && [ -z "$FALTA" ]; then
    # se prueba que la gpu responda dentro de un contenedor, antes de arrancar el programa
    if ! docker run --rm --runtime nvidia "$IMAGEN" python3 -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" >/dev/null 2>&1; then
        falta "La GPU no responde dentro de Docker (torch.cuda.is_available() es False). Revise el runtime nvidia y reinicie el equipo"
    fi
fi

if [ -n "$FALTA" ]; then
    echo "Para correr con la GPU en Docker falta:"
    printf '%s' "$FALTA"
    if [ "$CPU" = "0" ]; then
        echo "Se puede arrancar en modo CPU, que es mas lento y probablemente no llegue a 15 cuadros por segundo."
        if [ "$PROBAR" = "0" ] && [ -t 0 ]; then
            read -r -p "Arrancar en modo CPU? [s/N] " RESPUESTA
            case "$RESPUESTA" in
                s | S | si | SI) CPU=1 ;;
                *) exit 1 ;;
            esac
        else
            echo "Para arrancar en modo CPU: ./iniciar_jetson.sh --cpu"
            exit 1
        fi
    fi
fi

# en modo cpu sin docker usable queda la instalacion nativa, si existe
if [ "$CPU" = "1" ] && { [ "$DOCKER_OK" = "0" ] || [ -z "$BASE" ]; }; then
    [ -x ".venv/bin/python" ] || falla "No hay Docker ni instalacion nativa. Ejecute ./instalar_requisitos_jetson.sh o instale Docker, ver docs/jetson.md"
    .venv/bin/python -m scripts.revisar_python || exit 1
    echo "Modo CPU con la instalacion nativa, sin Docker."
    [ "$PROBAR" = "1" ] && { echo "Modo prueba, no se arranco nada."; exit 0; }
    export CUDA_VISIBLE_DEVICES=""
    [ "$MODO" = "demo" ] && exec ./iniciar_demo.sh
    setsid .venv/bin/python -m scripts.supervisor >/dev/null 2>&1 </dev/null &
    echo "Supervisor iniciado en modo CPU. Para cerrarlo: ./detener_demo.sh"
    exit 0
fi

[ -f "models/modelo_aves_humedal.pt" ] || falla "Falta el modelo en models/modelo_aves_humedal.pt"
[ -f "frontend/dist/index.html" ] || falla "Falta la interfaz compilada en frontend/dist"
[ -f "data/dexservatorio.db" ] || echo "AVISO: falta data/dexservatorio.db, el programa no arranca sin la base. El paquete para Linux ya la trae"
if [ "$MODO" = "programa" ] && [ ! -f "$DATOS/origen.txt" ]; then
    echo "AVISO: no hay origen de la camara guardado en $DATOS/origen.txt. Ver 'Origen de la camara en Linux' en docs/jetson.md"
fi

# volumenes, el programa de solo lectura, y data, models y la carpeta de datos del usuario con escritura
GPU=(--runtime nvidia)
[ "$CPU" = "1" ] && GPU=()
VOLUMENES=(-v "$RAIZ:/dexservatorio:ro" -v "$RAIZ/data:/dexservatorio/data" -v "$RAIZ/models:/dexservatorio/models" -v "$DATOS:/datos")
# la hora del equipo, de solo lectura, asi las estadisticas muestran la hora local y no la de utc
for ARCHIVO_HORA in /etc/localtime /etc/timezone; do
    if [ -e "$ARCHIVO_HORA" ]; then
        VOLUMENES+=(-v "$ARCHIVO_HORA:$ARCHIVO_HORA:ro")
    fi
done
# el mismo usuario que el dueno de los archivos, asi el origen privado, permisos 600, se puede leer adentro
USUARIO=(--user "$(id -u):$(id -g)" --group-add video)
ENTORNO=()
REINICIO=(--restart unless-stopped)
if [ "$MODO" = "demo" ]; then
    ENTORNO=(-e DEXSERVATORIO_VIDEO_SOURCE=data/videos/demo_aves_v2.mp4 -e DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO=1 -e DEXSERVATORIO_ROTACION=10)
    REINICIO=(--restart no)
fi
[ -f "$HOME/.config/dexservatorio/entorno" ] && ENTORNO+=(--env-file "$HOME/.config/dexservatorio/entorno")

case "$MODO" in
    exportar) COMANDO=(docker run --rm "${GPU[@]}" --ipc host "${USUARIO[@]}" "${VOLUMENES[@]}" "$IMAGEN" python3 -m scripts.exportar_tensorrt) ;;
    medir) COMANDO=(docker run --rm "${GPU[@]}" --ipc host "${USUARIO[@]}" "${VOLUMENES[@]}" "${ENTORNO[@]}" "$IMAGEN" python3 -m scripts.medir_fps) ;;
    *) COMANDO=(docker run -d --name "$CONTENEDOR" "${REINICIO[@]}" "${GPU[@]}" --network host --ipc host "${USUARIO[@]}" "${VOLUMENES[@]}" "${ENTORNO[@]}" "$IMAGEN") ;;
esac

if [ "$PROBAR" = "1" ]; then
    echo "Imagen base: $BASE"
    echo "Imagen del programa: $IMAGEN ($([ "$HAY_IMAGEN" = "1" ] && echo "ya existe" || echo "se construiria con docker/Dockerfile.jetson"))"
    echo "Comando: ${COMANDO[*]}"
    echo "Modo prueba, no se arranco nada."
    exit 0
fi

if [ "$HAY_IMAGEN" = "0" ]; then
    echo "Construyendo la imagen $IMAGEN desde $BASE, la primera vez baja unos 7 GB..."
    docker build --build-arg "BASE=$BASE" -t "$IMAGEN" -f docker/Dockerfile.jetson docker || falla "No se pudo construir la imagen"
fi
mkdir -p "$DATOS" && chmod 700 "$DATOS"

if [ "$MODO" = "exportar" ] || [ "$MODO" = "medir" ]; then
    exec "${COMANDO[@]}"
fi

PORT="$(python3 -c "from config import settings; print(settings.PORT)")" || falla "No se pudo leer el puerto desde config/settings.py"
URL="http://127.0.0.1:${PORT}/"
responde() {
    python3 -c "import urllib.request; urllib.request.urlopen('${URL}api/salud', timeout=2)" >/dev/null 2>&1
}
if docker ps --format '{{.Names}}' | grep -qx "$CONTENEDOR"; then
    echo "El programa ya esta corriendo en Docker."
else
    # un contenedor detenido de antes se quita para crearlo con la configuracion actual
    docker rm "$CONTENEDOR" >/dev/null 2>&1
    responde && falla "El puerto ${PORT} ya esta ocupado. Si corre la instalacion nativa, cierrela con ./detener_demo.sh"
    "${COMANDO[@]}" >/dev/null || falla "No se pudo arrancar el contenedor"
    echo "Esperando al servidor, hasta 120 intentos..."
    for _ in $(seq 1 120); do
        responde && break
        sleep 1
    done
    responde || falla "El servidor no respondio a tiempo. Revise: docker logs $CONTENEDOR y el log en $DATOS/logs"
fi
if [ -n "${DEXSERVATORIO_SIN_NAVEGADOR:-}" ]; then
    echo "Servidor listo en ${URL} y no se abre el navegador"
    exit 0
fi
echo "Servidor listo. Abriendo el navegador..."
xdg-open "$URL" >/dev/null 2>&1 &
exit 0
