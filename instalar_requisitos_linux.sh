#!/usr/bin/env bash
# instala el entorno de python del programa en un pc con linux x86_64, solo con cpu, necesita internet una vez
# las versiones salen de requirements.txt, torch y torchvision desde el indice de cpu de pytorch
# en un nvidia jetson se usa instalar_requisitos_jetson.sh, este instalador no toca nada de eso
# uso: ./instalar_requisitos_linux.sh [ruta de un python] [--probar]
#   sin ruta prueba python3.12, python3.13, python3.11, python3.14 y python3, en ese orden
#   --probar solo muestra lo que haria, sin crear nada ni descargar nada
# no usa sudo, si falta algo del sistema muestra el comando para instalarlo y se detiene
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1

USO="Uso: ./instalar_requisitos_linux.sh [ruta de un python] [--probar]"

falla() {
    echo "$1"
    exit 1
}

PROBAR=0
PY_SISTEMA=""
for ARG in "$@"; do
    case "$ARG" in
        --probar) PROBAR=1 ;;
        -*) falla "Opcion desconocida: $ARG. $USO" ;;
        *)
            [ -z "$PY_SISTEMA" ] || falla "$USO"
            PY_SISTEMA="$ARG"
            ;;
    esac
done

ARQ="$(uname -m)"
case "$ARQ" in
    x86_64 | amd64) ;;
    aarch64 | arm64) falla "Este equipo es $ARQ. En un NVIDIA Jetson se usa ./instalar_requisitos_jetson.sh" ;;
    *) falla "Este instalador es para un PC con Linux x86_64 y este equipo es $ARQ" ;;
esac
[ -f "requirements.txt" ] || falla "Falta requirements.txt. Copie de nuevo la carpeta completa del paquete."

# que python usar, el indicado o el primero que sirva, scripts.revisar_python decide el rango
if [ -z "$PY_SISTEMA" ]; then
    for CANDIDATO in python3.12 python3.13 python3.11 python3.14 python3; do
        if command -v "$CANDIDATO" >/dev/null && "$CANDIDATO" -m scripts.revisar_python >/dev/null 2>&1; then
            PY_SISTEMA="$CANDIDATO"
            break
        fi
    done
    [ -n "$PY_SISTEMA" ] || falla "No se encontro Python 3.11 a 3.14. Ubuntu 24.04 trae Python 3.12. En otra version instale python3.12 e indique su ruta: ./instalar_requisitos_linux.sh /usr/bin/python3.12"
else
    command -v "$PY_SISTEMA" >/dev/null || falla "No existe el python indicado: $PY_SISTEMA"
    "$PY_SISTEMA" -m scripts.revisar_python || exit 1
fi
"$PY_SISTEMA" -c "import sys; v = sys.version_info; print('Python %d.%d.%d en %s' % (v[0], v[1], v[2], sys.executable)); print('AVISO: el programa se probo con Python 3.12. Con esta version no esta probado.') if v[:2] != (3, 12) else None"
VERSION="$("$PY_SISTEMA" -c "import sys; print('%d.%d' % sys.version_info[:2])")"
"$PY_SISTEMA" -c "import venv, ensurepip" 2>/dev/null || falla "Falta el modulo venv de Python. Instale con: sudo apt install python${VERSION}-venv"

if [ "$PROBAR" = "1" ]; then
    "$PY_SISTEMA" -m scripts.preparar_instalacion --forzar cpu --probar
    exit $?
fi

# carpeta temporal propia para las listas de paquetes, se borra al salir
PLAN="$(mktemp -d)" || falla "No se pudo crear una carpeta temporal"
trap 'rm -rf "$PLAN"' EXIT
# revisa el .venv que exista y la conexion antes de crear o descargar nada
"$PY_SISTEMA" -m scripts.preparar_instalacion --forzar cpu "$PLAN" || exit 1
. "$PLAN/plan.sh"

echo "Se descargaran ${DEX_TAMANO} de paquetes."
if [ ! -x ".venv/bin/python" ]; then
    echo "Creando el entorno virtual .venv..."
    "$PY_SISTEMA" -m venv .venv || falla "No se pudo crear el entorno virtual .venv. Revise que la carpeta se pueda escribir y ejecute de nuevo."
else
    echo "El entorno virtual .venv ya existe y funciona, se reutiliza."
fi
PY=".venv/bin/python"

PIP_FALLA="La instalacion de paquetes fallo. Revise el mensaje de pip de arriba y la conexion a internet, y ejecute de nuevo."
echo "Instalando los paquetes comunes..."
"$PY" -m pip install --no-deps -r "$PLAN/principal.txt" || falla "$PIP_FALLA"
echo "Instalando PyTorch para CPU..."
"$PY" -m pip install --no-deps --index-url "$DEX_INDICE" -r "$PLAN/torch.txt" || falla "$PIP_FALLA"

echo
echo "Comprobaciones:"
"$PY" -c "import torch, torchvision, cv2, ultralytics; print('PyTorch:', torch.__version__, '| OpenCV:', cv2.__version__, '| Ultralytics:', ultralytics.__version__)" \
    || falla "Algun paquete no se pudo importar. Revise el mensaje de arriba."
"$PY" -c "from backend.plataforma import describe; print('Plataforma:', describe())"

# la base se crea desde la semilla si no existe, nunca se pisa una que ya tenga datos
if ! "$PY" -c "import sys; from config import settings; sys.exit(0 if settings.DB_PATH.is_file() else 1)"; then
    "$PY" -m scripts.cargar_semilla || falla "No se pudo crear la base de datos. Revise que exista data/semilla_especies.json."
fi
[ -f "models/modelo_aves_humedal.pt" ] || echo "AVISO: falta models/modelo_aves_humedal.pt. Copie de nuevo la carpeta completa del paquete antes de iniciar."
[ -f "data/videos/demo_aves_v2.mp4" ] || echo "AVISO: falta data/videos/demo_aves_v2.mp4. Copie de nuevo la carpeta completa del paquete antes de la demostracion."
echo
echo "Listo. Para la demostracion: ./iniciar_demo.sh"
exit 0
