import argparse
import json
import re
import socket
import sys
import urllib.request

from backend.instancia import ALREADY_RUNNING, running_supervisor
from config import settings

# ayuda a iniciar_demo.bat e iniciar_demo.sh a no fallar sin explicar por que
#   puerto  dice si el puerto esta libre, si lo usa este programa o si lo ocupa otro, con el programa y su pid
#   causa   busca en el log del supervisor la ultima causa conocida de que el servidor no arranque
# codigos de puerto: 0 libre, 3 ya corre este programa, 1 ocupado por otro (con el mensaje de una linea)
# y 4 si el puerto aun esta libre pero ya hay un supervisor vivo, por ejemplo en un doble clic

FREE, OURS, OTHER, STARTING = 0, 3, 1, 4
HEALTH_KEYS = {"ultimo_cuadro_utc", "segundos_desde_ultima_inferencia"}
LOG_TAIL_LINES = 400
BIND_PATTERN = re.compile(r"error while attempting to bind|Errno 10048|Errno 98\b|address already in use", re.IGNORECASE)
# lineas que explican la falla, de la mas clara a la mas general
CAUSE_PATTERNS = (
    re.compile(r"No se puede iniciar el servidor: .*"),
    re.compile(r"\b[A-Z]\w*(?:Error|Exception): .*"),
)


def port_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def answers_like_us(url, opener=urllib.request.urlopen):
    # solo este programa responde /api/salud con estas claves
    try:
        with opener(url, timeout=2) as response:
            payload = json.load(response)
    except (OSError, ValueError):
        return False
    return isinstance(payload, dict) and HEALTH_KEYS <= set(payload)


def port_owner(port):
    # programa que escucha en el puerto, puede faltar el nombre si el sistema no deja verlo
    try:
        import psutil

        for conn in psutil.net_connections(kind="tcp"):
            if conn.laddr and conn.laddr.port == port and conn.status == psutil.CONN_LISTEN and conn.pid:
                try:
                    return "%s (PID %d)" % (psutil.Process(conn.pid).name(), conn.pid)
                except psutil.Error:
                    return "PID %d" % conn.pid
    except Exception:
        pass
    return ""


def check_port(host=settings.HOST, port=settings.PORT, is_open=port_open, is_ours=answers_like_us, owner=port_owner,
               supervisor=running_supervisor):
    if not is_open(host, port):
        # mientras el primer servidor carga el modelo el puerto sigue libre
        if supervisor() is not None:
            return STARTING, ALREADY_RUNNING
        return FREE, ""
    if is_ours("http://%s:%d/api/salud" % (host, port)):
        return OURS, "El servidor ya esta corriendo."
    who = owner(port)
    who = (" por " + who) if who else " por otro programa"
    return OTHER, ("El puerto %d esta ocupado%s. Cierre ese programa o reinicie el PC y ejecute de nuevo." % (port, who))


def read_tail(path, lines=LOG_TAIL_LINES):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines()[-lines:]


def find_cause(lines, port=settings.PORT):
    # la ultima linea que explica la falla, el puerto ocupado se traduce a una frase clara
    for line in reversed(lines):
        if BIND_PATTERN.search(line):
            return "El puerto %d esta ocupado por otro programa. Cierrelo o reinicie el PC y ejecute de nuevo." % port
        for pattern in CAUSE_PATTERNS:
            match = pattern.search(line)
            if match:
                return match.group(0).strip()
    return ""


def log_path():
    return settings.USER_DATA_DIR / "logs" / "supervisor.log"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Revisiones de arranque de la demostracion")
    parser.add_argument("revision", choices=("puerto", "causa"))
    args = parser.parse_args(argv)
    if args.revision == "puerto":
        code, message = check_port()
        if message:
            print(message)
        return code
    path = log_path()
    cause = find_cause(read_tail(path))
    print("Causa: %s" % cause if cause else "No se encontro la causa en el log.")
    print("Log completo: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
