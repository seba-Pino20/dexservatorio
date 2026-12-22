import argparse
import logging
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

from backend.procesos import configure_logging, kill_tree
from config import settings

log = logging.getLogger("navegador")

EDGE_RELATIVE_PATH = Path("Microsoft") / "Edge" / "Application" / "msedge.exe"
PROGRAM_FILES_VARIABLES = ("ProgramFiles(x86)", "ProgramFiles")
# en linux, por ejemplo en el jetson, se usa chromium, con el nombre que tenga en cada distribucion
CHROMIUM_NAMES = ("chromium-browser", "chromium", "google-chrome", "google-chrome-stable")
REQUEST_TIMEOUT_SECONDS = 5
WAIT_LOG_EVERY_SECONDS = 60


class BrowserNotFound(Exception):
    pass


def find_edge(environ=os.environ):
    # se busca con las variables de windows, sin escribir rutas
    for name in PROGRAM_FILES_VARIABLES:
        base = environ.get(name)
        if base and (Path(base) / EDGE_RELATIVE_PATH).is_file():
            return Path(base) / EDGE_RELATIVE_PATH
    raise BrowserNotFound("No se encontró Microsoft Edge en la carpeta de archivos de programa")


def find_chromium(which=shutil.which):
    for name in CHROMIUM_NAMES:
        found = which(name)
        if found:
            return Path(found)
    raise BrowserNotFound("No se encontró Chromium. En Ubuntu se instala con: sudo apt install chromium-browser")


def find_browser(system=None, environ=os.environ, which=shutil.which):
    # edge en windows y chromium en linux
    if (system or sys.platform) == "win32":
        return find_edge(environ)
    return find_chromium(which)


def is_edge(browser):
    return Path(browser).stem.lower() == "msedge"


def browser_name(browser):
    return "Edge" if is_edge(browser) else "Chromium"


def profile_for(browser, default):
    # el chromium de snap no puede escribir en carpetas ocultas de la casa del usuario, su perfil va en ~/snap
    if "/snap/" in Path(browser).as_posix():
        return Path.home() / "snap" / "chromium" / "common" / "dexservatorio-navegador"
    return default


def kiosk_url():
    return f"http://{settings.HOST}:{settings.PORT}/"


def build_command(browser, profile_dir, url):
    if is_edge(browser):
        return [
            str(browser), "--kiosk", url, "--edge-kiosk-type=fullscreen", f"--user-data-dir={profile_dir}",
            "--no-first-run", "--no-default-browser-check", "--noerrdialogs",
            "--disable-session-crashed-bubble", "--overscroll-history-navigation=0", "--disable-pinch",
        ]
    # chromium, sin avisos de actualizacion ni del llavero, que en el quiosco nadie puede cerrar
    return [
        str(browser), "--kiosk", url, f"--user-data-dir={profile_dir}",
        "--no-first-run", "--no-default-browser-check", "--noerrdialogs", "--disable-infobars",
        "--disable-session-crashed-bubble", "--overscroll-history-navigation=0", "--disable-pinch",
        "--check-for-update-interval=31536000", "--password-store=basic",
    ]


def server_ready():
    try:
        with urllib.request.urlopen(kiosk_url(), timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return response.status == 200
    except OSError:
        return False


class KioskLauncher:
    def __init__(self, command, probe=server_ready, popen=subprocess.Popen, kill=kill_tree, sleep=None,
                 stop_event=None):
        self._command = command
        self._probe = probe
        self._popen = popen
        self._kill = kill
        self._stop = stop_event or threading.Event()
        self._sleep = sleep or self._stop.wait

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.is_set():
            self._wait_for_server()
            if self._stop.is_set():
                break
            process = self._popen(self._command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            log.info("Navegador iniciado (pid %s)", process.pid)
            try:
                code = self._watch(process)
            except BaseException:
                self._kill(process.pid)
                raise
            if self._stop.is_set():
                self._kill(process.pid)
                break
            log.warning("El navegador se cerró (código %s). Se vuelve a abrir en %s s",
                        code, settings.KIOSK_RELAUNCH_SECONDS)
            self._sleep(settings.KIOSK_RELAUNCH_SECONDS)
        log.info("Lanzador del navegador detenido")

    def _wait_for_server(self):
        waited = 0
        while not self._stop.is_set() and not self._probe():
            if waited % WAIT_LOG_EVERY_SECONDS == 0:
                log.info("Esperando a que el servidor responda")
            self._sleep(settings.KIOSK_POLL_SECONDS)
            waited += settings.KIOSK_POLL_SECONDS

    def _watch(self, process):
        while not self._stop.is_set():
            code = process.poll()
            if code is not None:
                return code
            self._sleep(settings.SUPERVISOR_POLL_SECONDS)
        return None


def main(argv=None, find=find_browser, probe=server_ready, popen=subprocess.Popen):
    parser = argparse.ArgumentParser(description="Abre el navegador en modo quiosco a pantalla completa, Edge en Windows y Chromium en Linux")
    parser.add_argument("--probar", action="store_true", help="muestra qué haría, sin abrir el navegador")
    args = parser.parse_args(argv)

    try:
        browser = find()
    except BrowserNotFound as error:
        print(f"No se puede abrir el quiosco: {error}", file=sys.stderr)
        return 1
    profile_dir = profile_for(browser, settings.KIOSK_PROFILE_DIR)
    command = build_command(browser, profile_dir, kiosk_url())

    if args.probar:
        profile = str(profile_dir).replace(str(settings.USER_DATA_DIR), "<carpeta de datos del usuario>")
        shown = [part.replace(str(profile_dir), profile) for part in command[1:]]
        print(f"{browser_name(browser)} encontrado: sí")
        print("Servidor responde:", "sí" if probe() else "no")
        print("Argumentos:", " ".join(shown))
        return 0

    configure_logging("navegador")
    launcher = KioskLauncher(command, probe=probe, popen=popen)
    try:
        launcher.run()
    except KeyboardInterrupt:
        launcher.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
