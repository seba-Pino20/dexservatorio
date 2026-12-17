#!/usr/bin/env bash
# instala a mano el arranque automatico en linux, por ejemplo en el jetson, con dos servicios de usuario de systemd
#   dexservatorio.service            supervisor del servidor
#   dexservatorio-navegador.service  chromium en modo quiosco
# no se ejecuta solo ni lo llama ningun otro script, no usa sudo
# uso desde la carpeta del programa
#   scripts/linux/instalar_servicio.sh --probar        muestra los servicios que instalaria, sin tocar nada
#   scripts/linux/instalar_servicio.sh                 instala y habilita los dos servicios
#   scripts/linux/instalar_servicio.sh --solo-servidor no instala el del navegador
#   scripts/linux/instalar_servicio.sh --docker        solo el del navegador, con el python del sistema, porque el
#                                                      servidor lo levanta docker con iniciar_jetson.sh
set -u

AQUI="$(dirname "$(readlink -f "$0")")"
RAIZ="$(readlink -f "$AQUI/../..")"
DESTINO="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PROBAR=0
DOCKER=0
SERVICIOS="dexservatorio.service dexservatorio-navegador.service"
for ARG in "$@"; do
    case "$ARG" in
        --probar) PROBAR=1 ;;
        --solo-servidor) SERVICIOS="dexservatorio.service" ;;
        --docker) DOCKER=1; SERVICIOS="dexservatorio-navegador.service" ;;
        *) echo "Opcion desconocida: $ARG"; exit 1 ;;
    esac
done

falla() {
    echo "$1"
    exit 1
}

# systemd usa el signo de porcentaje para sus propias variables y las comillas en las rutas complican la plantilla
case "$RAIZ" in
    *%* | *\"* | *\\*) falla "La ruta de la carpeta del programa tiene %, comillas o barras invertidas. Muevala a una ruta simple, por ejemplo ~/dexservatorio" ;;
esac
[ -x "$RAIZ/.venv/bin/python" ] || [ "$PROBAR" = "1" ] || [ "$DOCKER" = "1" ] || falla "Falta el entorno virtual. Ejecute primero ./instalar_requisitos_jetson.sh"
[ -f "$RAIZ/models/modelo_aves_humedal.pt" ] || echo "AVISO: falta models/modelo_aves_humedal.pt"
[ -f "$RAIZ/frontend/dist/index.html" ] || echo "AVISO: falta la interfaz compilada en frontend/dist"
DATOS="${DEXSERVATORIO_DATOS:-${XDG_DATA_HOME:-$HOME/.local/share}/dexservatorio}"
if [ ! -f "$DATOS/origen.txt" ]; then
    echo "AVISO: no hay origen de la camara guardado. Ejecute: .venv/bin/python -m scripts.configurar_origen"
fi

for SERVICIO in $SERVICIOS; do
    # el reemplazo se hace con python y no con sed, asi la ruta no necesita escapes, PYTHON permite elegir otro interprete
    # con --docker el navegador corre con el python del sistema, no hay .venv
    INTERPRETE='"__RAIZ__/.venv/bin/python"'
    [ "$DOCKER" = "1" ] && INTERPRETE="/usr/bin/python3"
    CONTENIDO="$("${PYTHON:-python3}" -c 'import sys; print(open(sys.argv[1], encoding="utf-8").read().replace("\"__RAIZ__/.venv/bin/python\"", sys.argv[3]).replace("__RAIZ__", sys.argv[2]), end="")' "$AQUI/$SERVICIO" "$RAIZ" "$INTERPRETE")" \
        || falla "No se pudo preparar $SERVICIO"
    if [ "$PROBAR" = "1" ]; then
        echo "----- $DESTINO/$SERVICIO"
        echo "$CONTENIDO"
        continue
    fi
    mkdir -p "$DESTINO" || falla "No se pudo crear $DESTINO"
    printf '%s\n' "$CONTENIDO" > "$DESTINO/$SERVICIO" || falla "No se pudo escribir $DESTINO/$SERVICIO"
    echo "Escrito $DESTINO/$SERVICIO"
done
if [ "$PROBAR" = "1" ]; then
    echo "Modo prueba, no se instalo nada."
    exit 0
fi

systemctl --user daemon-reload || falla "systemctl --user no respondio. Este script debe correr en la sesion del usuario del quiosco"
# shellcheck disable=SC2086
systemctl --user enable $SERVICIOS || falla "No se pudieron habilitar los servicios"
echo
echo "Servicios instalados y habilitados. Arrancan al iniciar la sesion de este usuario."
echo "Para iniciarlos ahora: systemctl --user start $SERVICIOS"
echo "Para ver el estado: systemctl --user status dexservatorio"
echo
echo "Pasos a mano que este script no hace (necesitan sudo, ver docs/jetson.md):"
echo "  - que el servidor arranque al encender aunque nadie inicie sesion: sudo loginctl enable-linger $USER"
echo "  - que el equipo inicie sesion solo con este usuario, para que se abra el quiosco: inicio de sesion automatico en GDM"
exit 0
