#!/usr/bin/env bash
# quita los servicios de usuario de systemd de dexservatorio, si estan corriendo los detiene antes
# no borra los logs, el origen de la camara ni el perfil del navegador
# uso, scripts/linux/quitar_servicio.sh --probar para ver lo que haria sin quitar nada
set -u

DESTINO="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PROBAR=0
[ "${1:-}" = "--probar" ] && PROBAR=1

for SERVICIO in dexservatorio-navegador.service dexservatorio.service; do
    if [ ! -f "$DESTINO/$SERVICIO" ]; then
        echo "No existe $SERVICIO"
        continue
    fi
    if [ "$PROBAR" = "1" ]; then
        echo "Se detendria, deshabilitaria y quitaria $DESTINO/$SERVICIO"
        continue
    fi
    systemctl --user disable --now "$SERVICIO"
    rm -f "$DESTINO/$SERVICIO"
    echo "Quitado $SERVICIO"
done
[ "$PROBAR" = "1" ] || systemctl --user daemon-reload
exit 0
