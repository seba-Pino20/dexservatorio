import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request

# la version de python se revisa antes de importar lo demas, asi un python que no sirve da un mensaje de una linea
from scripts.revisar_python import exit_if_unsupported

exit_if_unsupported()

from backend import instancia  # noqa: E402
from backend.origen_cifrado import SourceError, load_source  # noqa: E402
from backend.plataforma import describe
from backend.procesos import (
    CREATE_SUSPENDED, KillOnCloseJob, child_options, configure_logging, kill_tree, resume_process, scrub_urls,
)
from config import settings

log = logging.getLogger("supervisor")
server_log = logging.getLogger("servidor")


def evaluate_health(payload):
    # con cuadros recientes y sin inferencia reciente el servidor esta trabado
    # sin cuadros recientes el problema es la fuente de video y el servidor ya la reintenta solo
    frame_age = payload.get("segundos_desde_ultimo_cuadro")
    inference_age = payload.get("segundos_desde_ultima_inferencia")
    if frame_age is None or frame_age > settings.HEALTH_FRAME_RECENT_SECONDS:
        return True, "sin cuadros recientes, se espera a la fuente de video"
    if inference_age is None or inference_age > settings.HEALTH_INFERENCE_STALE_SECONDS:
        return False, "llegan cuadros pero la inferencia no avanza"
    return True, "bien"


def fetch_health():
    url = f"http://{settings.HOST}:{settings.PORT}/api/salud"
    with urllib.request.urlopen(url, timeout=settings.HEALTH_REQUEST_TIMEOUT_SECONDS) as response:
        return json.load(response)


def restart_delay(failures):
    delays = settings.RESTART_BACKOFF_SECONDS
    return delays[min(failures, len(delays) - 1)]


def build_environment():
    environment = dict(os.environ)
    environment["PYTHONUNBUFFERED"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    # el origen cifrado, si existe, tiene prioridad y solo llega al proceso del servidor
    # la demostracion lo ignora a proposito para usar siempre su video de prueba
    if settings.env_flag(settings.IGNORE_STORED_SOURCE_ENV):
        log.info("Se ignora el origen guardado, se usa la variable %s", settings.VIDEO_SOURCE_ENV)
        return environment
    try:
        source = load_source()
    except SourceError as error:
        log.error("No se pudo leer el origen del video guardado: %s", error)
        source = None
    if source:
        environment[settings.VIDEO_SOURCE_ENV] = source
    return environment


class Supervisor:
    def __init__(self, command, environment, probe=fetch_health, popen=subprocess.Popen, kill=kill_tree,
                 clock=time.monotonic, sleep=None, stop_event=None, job=None, resume=resume_process,
                 extra_options=None):
        self._job = job
        # opciones extra para crear el servidor, en linux lo atan al supervisor
        self._extra_options = extra_options or {}
        self._resume = resume
        self._command = command
        self._environment = environment
        self._probe = probe
        self._popen = popen
        self._kill = kill
        self._clock = clock
        self._stop = stop_event or threading.Event()
        self._sleep = sleep or self._stop.wait

    def stop(self):
        self._stop.set()

    def run(self):
        failures = 0
        while not self._stop.is_set():
            started = self._clock()
            reason, code = self._serve()
            if self._stop.is_set():
                break
            # solo este codigo detiene al supervisor, una caida con cualquier otro se reinicia como siempre
            if reason == "salida" and code == settings.STOP_EXIT_CODE:
                log.info("El servidor se cerró de forma ordenada a pedido. Supervisor detenido sin reiniciarlo")
                break
            lived = self._clock() - started
            if lived >= settings.SUPERVISOR_STABLE_SECONDS:
                failures = 0
            if reason == "salida" and code == settings.CONFIG_ERROR_EXIT_CODE:
                delay = settings.CONFIG_ERROR_WAIT_SECONDS
                log.error("El servidor no pudo arrancar por un error de configuración (código %s). "
                          "Se reintenta en %s s", code, delay)
            else:
                delay = restart_delay(failures)
                detail = f"terminó con código {code}" if reason == "salida" else "dejó de responder bien"
                log.warning("El servidor %s tras %s s. Se reinicia en %s s", detail, int(lived), delay)
            failures += 1
            self._sleep(delay)
        log.info("Supervisor detenido")

    def _start_process(self):
        options = dict(cwd=settings.BASE_DIR, env=self._environment(), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **self._extra_options)
        if self._job is None:
            return self._popen(self._command, **options)
        # se crea detenido, se mete en el grupo y recien ahi corre, para que todo lo que cree quede dentro
        process = self._popen(self._command, creationflags=CREATE_SUSPENDED, **options)
        try:
            self._job.add(process.pid)
        except OSError as error:
            log.error("No se pudo agrupar el servidor para cerrarlo si el supervisor se detiene: %s", error)
        finally:
            self._resume(process.pid)
        return process

    def _serve(self):
        process = self._start_process()
        log.info("Servidor iniciado (pid %s)", process.pid)
        reader = threading.Thread(target=self._read_output, args=(process,), daemon=True)
        reader.start()
        try:
            return self._watch(process)
        except BaseException:
            self._kill(process.pid)
            raise
        finally:
            reader.join(timeout=1)

    def _watch(self, process):
        started = self._clock()
        next_check = started + settings.HEALTH_STARTUP_GRACE_SECONDS
        bad_checks = 0
        while True:
            if self._stop.is_set():
                self._kill(process.pid)
                return "detenido", None
            code = process.poll()
            if code is not None:
                return "salida", code
            now = self._clock()
            if now >= next_check:
                next_check = now + settings.HEALTH_CHECK_INTERVAL_SECONDS
                healthy, detail = self._check()
                if healthy:
                    bad_checks = 0
                else:
                    bad_checks += 1
                    log.warning("Revisión de salud fallida %s de %s: %s",
                                bad_checks, settings.HEALTH_FAILURES_TO_RESTART, detail)
                if bad_checks >= settings.HEALTH_FAILURES_TO_RESTART:
                    self._kill(process.pid)
                    return "salud", None
            self._sleep(settings.SUPERVISOR_POLL_SECONDS)

    def _check(self):
        try:
            payload = self._probe()
        except Exception as exc:
            # solo el tipo del error, el texto puede traer direcciones
            return False, f"sin respuesta ({type(exc).__name__})"
        return evaluate_health(payload)

    def _read_output(self, process):
        for line in process.stdout:
            text = scrub_urls(line.rstrip())
            if text:
                server_log.info("%s", text)


def main():
    configure_logging("supervisor")
    # una sola demostracion a la vez, un segundo supervisor sale sin arrancar otro servidor
    if not instancia.acquire():
        log.info("%s", instancia.ALREADY_RUNNING)
        print(instancia.ALREADY_RUNNING)
        return 0
    log.info("Plataforma: %s", describe())
    # si este proceso muere, incluso a la fuerza, el servidor muere con el, en windows con el grupo de procesos
    # y en linux con la senal de muerte del padre
    job = KillOnCloseJob() if sys.platform == "win32" else None
    supervisor = Supervisor([sys.executable, "-m", "scripts.iniciar_servidor"], build_environment, job=job,
                            extra_options=child_options())
    try:
        supervisor.run()
    except KeyboardInterrupt:
        supervisor.stop()
    finally:
        instancia.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
