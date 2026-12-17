#!/usr/bin/env bash
# igual que iniciar_demo.sh, con el mismo video y el mismo tiempo por ficha, pero el servidor escucha en la red local
# para abrir la interfaz desde un telefono, solo este archivo activa el modo red, nunca es el valor por defecto
# atencion, expone el video y la api a toda la red local, sin contrasena, usar solo en una red de confianza
# para cerrar todo, ./detener_demo.sh
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=".venv/bin/python"

echo "============================================================"
echo " MODO RED: el servidor va a escuchar en la red local."
echo " Cualquier equipo de esa red podra ver el video y la API"
echo " sin contrasena. Use solo una red de confianza."
echo " Si el equipo tiene firewall (ufw), debe permitir el puerto"
echo " del programa solo desde la red local."
echo "============================================================"
echo

export DEXSERVATORIO_RED=1
./iniciar_demo.sh || exit 1

echo
PORT="$("$PY" -c "from config import settings; print(settings.PORT)")"
ENCONTRADA=0
for IP in $("$PY" -m scripts.ip_local); do
    if "$PY" -c "import urllib.request; urllib.request.urlopen('http://${IP}:${PORT}/api/salud', timeout=2)" >/dev/null 2>&1; then
        echo "Abra esto en el telefono, conectado a la misma red: http://${IP}:${PORT}"
        ENCONTRADA=1
    fi
done
if [ "$ENCONTRADA" = "0" ]; then
    echo "No se pudo comprobar la direccion del equipo en la red."
    echo "Si el servidor ya estaba corriendo solo en este equipo, ejecute ./detener_demo.sh y abra este archivo de nuevo."
    echo "Tambien revise que el equipo este conectado a la red y que el firewall permita el puerto ${PORT}."
fi
exit 0
