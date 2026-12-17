#!/usr/bin/env bash
# cierra el supervisor y el servidor de la demostracion, con todos sus procesos, no cierra el navegador
# si el programa esta instalado como servicio de systemd, se detiene con systemctl --user stop dexservatorio
set -u

cd "$(dirname "$(readlink -f "$0")")" || exit 1
PY=".venv/bin/python"
PATRON='scripts\.(supervisor|iniciar_servidor)'
YO="$(id -u)"

if ! pgrep -u "$YO" -f "$PATRON" >/dev/null; then
    echo "No hay ninguna demostracion corriendo."
else
    # primero se pide que terminen y se espera hasta 15 s, despues se fuerza
    pkill -TERM -u "$YO" -f "$PATRON"
    for _ in $(seq 1 30); do
        pgrep -u "$YO" -f "$PATRON" >/dev/null || break
        sleep 0.5
    done
    pkill -KILL -u "$YO" -f "$PATRON" 2>/dev/null
    sleep 1
    if pgrep -u "$YO" -f "$PATRON" >/dev/null; then
        echo "Quedan procesos del proyecto."
        exit 1
    fi
    echo "Supervisor y servidor cerrados."
fi

# el puerto se revisa con python, sin depender de otras herramientas
if [ -x "$PY" ]; then
    PORT="$("$PY" -c "from config import settings; print(settings.PORT)")"
    if "$PY" -c "import socket, sys; s = socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', ${PORT})) else 1)"; then
        echo "El puerto ${PORT} esta libre."
    else
        echo "El puerto ${PORT} sigue ocupado por otro proceso."
        exit 1
    fi
fi
exit 0
