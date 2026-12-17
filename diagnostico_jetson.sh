#!/usr/bin/env bash
# diagnostico del jetson en un solo bloque, para correr primero al tener el equipo
# solo lee, no instala nada, no usa sudo ni baja imagenes, si algo no se puede saber dice no disponible
# uso, ./diagnostico_jetson.sh, y se copia el bloque completo
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1
TEGRA="${NV_TEGRA_RELEASE:-/etc/nv_tegra_release}"
IMAGEN="dexservatorio-jetson:8.4.183-jp6"
ND="no disponible"

valor() {
    # muestra lo que entregue el comando, o no disponible si falla o no entrega nada
    local salida
    salida="$("$@" 2>/dev/null | head -n 1)"
    echo "${salida:-$ND}"
}

MODELO="$ND"
[ -r /proc/device-tree/model ] && MODELO="$(tr -d '\0' </proc/device-tree/model)"
L4T="$ND"
[ -r "$TEGRA" ] && L4T="$(sed -n 's/^# R\([0-9]*\) (release), REVISION: \([0-9.]*\).*/R\1.\2/p' "$TEGRA")"
JETPACK="$(valor dpkg-query -W -f='${Version}' nvidia-jetpack)"
case "$L4T" in
    R36.4*) JP_L4T="JetPack 6.1 o 6.2" ;;
    R36.3*) JP_L4T="JetPack 6.0" ;;
    R36*) JP_L4T="JetPack 6" ;;
    R35*) JP_L4T="JetPack 5" ;;
    R32*) JP_L4T="JetPack 4" ;;
    *) JP_L4T="$ND" ;;
esac
SISTEMA="$ND"
[ -r /etc/os-release ] && SISTEMA="$(. /etc/os-release && echo "${PRETTY_NAME:-$ND}")"

PYTHON="$(valor python3 --version)"
REVISION_PY="$ND"
command -v python3 >/dev/null && REVISION_PY="$(python3 -m scripts.revisar_python 2>/dev/null || true)"
[ -z "$REVISION_PY" ] && command -v python3 >/dev/null && REVISION_PY="sirve para el programa"
VENV="no existe"
[ -x .venv/bin/python ] && VENV="$(valor .venv/bin/python --version)"

CUDA="$ND"
if [ -r /usr/local/cuda/version.json ]; then
    CUDA="$(sed -n 's/.*"cuda" *: *{ *"name" *: *"[^"]*" *, *"version" *: *"\([0-9.]*\)".*/\1/p' /usr/local/cuda/version.json | head -n 1)"
    [ -z "$CUDA" ] && CUDA="$(grep -o '"version" *: *"[0-9.]*"' /usr/local/cuda/version.json | head -n 1 | grep -o '[0-9.]*')"
elif command -v nvcc >/dev/null; then
    CUDA="$(nvcc --version | sed -n 's/.*release \([0-9.]*\).*/\1/p')"
fi
[ -z "$CUDA" ] && CUDA="$ND"
TENSORRT="$(valor dpkg-query -W -f='${Version}' tensorrt)"
TENSORRT_PY="$(valor python3 -c 'import tensorrt; print(tensorrt.__version__)')"

MEMORIA="$ND"
command -v free >/dev/null && MEMORIA="$(free -m | awk '/^Mem:/ {printf "%d MB en total, %d MB libres", $2, $7} /^Swap:/ {printf ", swap %d MB", $2}')"
DISCO="$(df -h . 2>/dev/null | awk 'NR == 2 {print $4 " libres de " $2 " en " $6}')"
[ -z "$DISCO" ] && DISCO="$ND"
MODO_ENERGIA="$(valor nvpmodel -q)"

DOCKER="no instalado"
DOCKER_USABLE="no"
RUNTIME_NVIDIA="no"
IMAGEN_LISTA="no"
if command -v docker >/dev/null; then
    DOCKER="$(valor docker --version)"
    if docker info >/dev/null 2>&1; then
        DOCKER_USABLE="si"
        docker info --format '{{range $k, $v := .Runtimes}}{{$k}} {{end}}' 2>/dev/null | grep -qw nvidia && RUNTIME_NVIDIA="si"
        docker image inspect "$IMAGEN" >/dev/null 2>&1 && IMAGEN_LISTA="si"
        DISCO_DOCKER="$(df -h "$(docker info --format '{{.DockerRootDir}}' 2>/dev/null)" 2>/dev/null | awk 'NR == 2 {print $4 " libres"}')"
    else
        DOCKER_USABLE="no, este usuario no puede usar docker (grupo docker)"
    fi
fi

# la gpu se prueba sin instalar ni bajar nada, con lo que ya exista
GPU="no se pudo comprobar sin instalar nada"
if [ "$IMAGEN_LISTA" = "si" ] && [ "$RUNTIME_NVIDIA" = "si" ]; then
    if docker run --rm --runtime nvidia "$IMAGEN" python3 -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" >/dev/null 2>&1; then
        GPU="responde, dentro de Docker"
    else
        GPU="NO responde dentro de Docker"
    fi
elif [ -x .venv/bin/python ]; then
    if .venv/bin/python -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" >/dev/null 2>&1; then
        GPU="responde, con la instalacion nativa"
    else
        GPU="NO responde con la instalacion nativa"
    fi
elif ls /dev/nvhost-gpu /dev/nvgpu/igpu0 >/dev/null 2>&1; then
    GPU="el dispositivo de la gpu existe, sin probar con pytorch"
fi

echo "===== Diagnostico de Dexservatorio en el Jetson ====="
echo "Fecha: $(date '+%Y-%m-%d %H:%M')"
echo "Modelo: $MODELO"
echo "Jetson Linux (L4T): $L4T ($JP_L4T)"
echo "Paquete nvidia-jetpack: $JETPACK"
echo "Sistema: $SISTEMA, $(uname -m)"
echo "Python del sistema: $PYTHON, $REVISION_PY"
echo "Python de .venv: $VENV"
echo "CUDA: $CUDA"
echo "TensorRT: paquete $TENSORRT, para Python $TENSORRT_PY"
echo "Memoria: $MEMORIA"
echo "Disco: $DISCO"
echo "Modo de energia: $MODO_ENERGIA"
echo "Docker: $DOCKER"
echo "Docker usable por este usuario: $DOCKER_USABLE"
echo "Runtime nvidia en Docker: $RUNTIME_NVIDIA"
echo "Imagen $IMAGEN: $IMAGEN_LISTA${DISCO_DOCKER:+, disco de Docker ${DISCO_DOCKER}}"
echo "GPU: $GPU"
echo "Direcciones de red: $(valor hostname -I)"
echo "====================================================="
exit 0
