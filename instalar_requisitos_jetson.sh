#!/usr/bin/env bash
# instala el entorno de python del programa en un nvidia jetson con jetpack 6 y python 3.10, necesita internet una vez
# crea .venv con acceso a los paquetes del sistema, porque tensorrt viene con jetpack y no se instala con pip
# instala requirements-jetson.txt sin dependencias automaticas, y torch y torchvision desde las ruedas para jetpack
# las ruedas se pueden cambiar con las variables TORCH_WHL y TORCHVISION_WHL, ver docs/jetson.md
# no usa sudo, si falta algo del sistema muestra el comando para instalarlo y se detiene
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1

# ruedas de torch 2.10.0 y torchvision 0.25.0 para jetpack 6.1 con python 3.10, las que indica la guia de ultralytics
# para jetson, ver docs/jetson.md para otras versiones de jetpack y para las ruedas de nvidia
RUEDAS="https://github.com/ultralytics/assets/releases/download/v0.0.0"
TORCH_JP61="${RUEDAS}/torch-2.10.0-cp310-cp310-linux_aarch64.whl"
TORCHVISION_JP61="${RUEDAS}/torchvision-0.25.0-cp310-cp310-linux_aarch64.whl"

falla() {
    echo "$1"
    exit 1
}

# revisiones del equipo, sin instalar nada todavia
[ "$(uname -m)" = "aarch64" ] || falla "Este instalador es para un Jetson (aarch64). Este equipo es $(uname -m). En Windows se usa instalar_requisitos.bat"
command -v python3 >/dev/null || falla "Falta python3. JetPack 6 lo trae, revise la instalacion del sistema"
# la version de python se revisa antes de todo, con un mensaje de una linea si no sirve, en el jetson solo 3.10
python3 -m scripts.revisar_python || exit 1
python3 -c "import venv, ensurepip" 2>/dev/null || falla "Falta el modulo venv. Instale con: sudo apt install python3-venv python3-pip"
ldconfig -p | grep -q "libopenblas" || falla "Falta OpenBLAS, que torch necesita. Instale con: sudo apt install libopenblas-dev"

# version de jetson linux, por ejemplo R36 revision 4.0 es jetpack 6.1 o 6.2
L4T=""
if [ -f /etc/nv_tegra_release ]; then
    L4T="$(sed -n 's/^# R\([0-9]*\) (release), REVISION: \([0-9.]*\).*/\1.\2/p' /etc/nv_tegra_release)"
    echo "Jetson Linux: R${L4T}"
else
    echo "AVISO: no se encontro /etc/nv_tegra_release, este equipo no parece un Jetson"
fi

TORCH="${TORCH_WHL:-}"
TORCHVISION="${TORCHVISION_WHL:-}"
if [ -z "$TORCH" ] || [ -z "$TORCHVISION" ]; then
    case "$L4T" in
        36.4*)
            TORCH="$TORCH_JP61"
            TORCHVISION="$TORCHVISION_JP61"
            ;;
        *)
            falla "No hay ruedas de torch elegidas para Jetson Linux R${L4T:-desconocido}. Defina TORCH_WHL y TORCHVISION_WHL segun docs/jetson.md y vuelva a ejecutar"
            ;;
    esac
fi

# antes de crear o descargar nada, que el .venv que exista funcione y que haya internet
REVISAR=(python3 -m scripts.preparar_instalacion --revisar-entorno --url "$TORCH" --url "$TORCHVISION")
"${REVISAR[@]}" || exit 1

if [ ! -x ".venv/bin/python" ]; then
    echo "Creando el entorno virtual .venv con acceso a los paquetes del sistema (TensorRT)..."
    python3 -m venv --system-site-packages .venv || falla "No se pudo crear .venv"
fi
PY=".venv/bin/python"

echo "Instalando las dependencias de requirements-jetson.txt..."
"$PY" -m pip install --no-deps -r requirements-jetson.txt || falla "Fallo la instalacion de requirements-jetson.txt"
echo "Instalando torch y torchvision para JetPack..."
"$PY" -m pip install --no-deps "$TORCH" "$TORCHVISION" || falla "Fallo la instalacion de torch o torchvision"

echo
echo "Comprobaciones:"
"$PY" -c "import torch; print('PyTorch:', torch.__version__, '| CUDA disponible:', 'si' if torch.cuda.is_available() else 'NO')" \
    || falla "torch no se pudo importar"
"$PY" -c "import torchvision, cv2, ultralytics; print('torchvision:', torchvision.__version__, '| OpenCV:', cv2.__version__, '| Ultralytics:', ultralytics.__version__)" \
    || falla "Falta algun paquete"
if "$PY" -c "import tensorrt; print('TensorRT:', tensorrt.__version__)"; then
    :
else
    echo "AVISO: no se encontro TensorRT para Python. El programa funciona con el modelo .pt, pero mas lento. Ver docs/jetson.md"
fi
"$PY" -c "from backend.plataforma import describe; print('Plataforma:', describe())"

# la base se crea desde la semilla si no existe, nunca se pisa una que ya tenga datos
if ! "$PY" -c "import sys; from config import settings; sys.exit(0 if settings.DB_PATH.is_file() else 1)"; then
    "$PY" -m scripts.cargar_semilla || falla "No se pudo crear la base de datos"
fi
[ -f "models/modelo_aves_humedal.pt" ] || echo "AVISO: falta models/modelo_aves_humedal.pt. Copie de nuevo la carpeta completa del paquete antes de iniciar."
[ -f "data/videos/demo_aves_v2.mp4" ] || echo "AVISO: falta data/videos/demo_aves_v2.mp4. Copie de nuevo la carpeta completa del paquete antes de la demostracion."
command -v chromium-browser >/dev/null || command -v chromium >/dev/null \
    || echo "AVISO: falta Chromium para el quiosco. Instale con: sudo apt install chromium-browser"
echo
echo "Listo. Para la demostracion: ./iniciar_demo.sh"
exit 0
