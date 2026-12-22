import json
import logging
import socket
import threading
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from config import settings
from scripts import iniciar_servidor
from scripts.supervisor import Supervisor

WRITE = {settings.ADMIN_HEADER: "1"}


class Pipeline:
    def __init__(self, events=None):
        self.events = events if events is not None else []

    def start(self):
        self.events.append("pipeline inicia")

    def stop(self):
        self.events.append("pipeline se detiene")


# --- supervisor: solo el codigo propio lo detiene ---

class FakeProc:
    def __init__(self, rig, spec):
        self.pid = 1000 + len(rig.launches)
        self.started = rig.now
        self.spec = spec
        self.stdout = iter(())
        self.rig = rig

    def poll(self):
        if self.rig.now - self.started >= self.spec["lives"]:
            return self.spec["code"]
        return None


class Rig:
    # reloj y procesos simulados, dormir adelanta el reloj
    def __init__(self, script, limit):
        self.now = 0.0
        self.limit = limit
        self.script = list(script)
        self.launches = []
        self.stop = threading.Event()

    def sleep(self, seconds):
        self.now += seconds
        if self.now >= self.limit:
            self.stop.set()

    def popen(self, command, **kwargs):
        spec = self.script[len(self.launches)] if len(self.launches) < len(self.script) else {"lives": 10**9, "code": 0}
        proc = FakeProc(self, spec)
        self.launches.append(proc)
        return proc

    def run(self):
        Supervisor(["servidor"], dict, probe=lambda: {}, popen=self.popen, kill=lambda pid: None, clock=lambda: self.now,
                   sleep=self.sleep, stop_event=self.stop).run()
        return [proc.started for proc in self.launches]


def test_the_stop_exit_code_ends_the_supervisor_without_restarting(caplog):
    rig = Rig([{"lives": 20, "code": settings.STOP_EXIT_CODE}], limit=1000)
    with caplog.at_level(logging.INFO):
        assert rig.run() == [0]
    assert rig.now < 1000 and "se cerró de forma ordenada" in caplog.text


@pytest.mark.parametrize("code", [0, 1, 3, -1, settings.CONFIG_ERROR_EXIT_CODE])
def test_any_other_exit_is_still_restarted(code):
    rig = Rig([{"lives": 20, "code": code}] * 2, limit=700)
    assert len(rig.run()) >= 2


def test_a_crash_then_a_stop_request_restarts_once_and_then_stops():
    rig = Rig([{"lives": 20, "code": 1}, {"lives": 20, "code": settings.STOP_EXIT_CODE}], limit=1000)
    assert rig.run() == [0, 25]


# --- ruta POST /api/cerrar ---

def client(tmp_path, calls, address=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000", on_stop=True):
    dist = tmp_path / "dist"
    dist.mkdir(exist_ok=True)
    app = create_app(Pipeline(), dist_dir=dist, on_stop_request=(lambda: calls.append("cerrar")) if on_stop else None)
    return TestClient(app, client=address, base_url=base_url)


def test_stop_is_accepted_only_from_127_0_0_1_with_the_header(tmp_path):
    calls = []
    response = client(tmp_path, calls).post("/api/cerrar", headers=WRITE)
    assert response.status_code == 202 and calls == ["cerrar"]


@pytest.mark.parametrize("address,base_url,headers", [
    # pedido que llega por la ip del equipo en la red local, como con iniciar_red.bat
    (("192.168.1.50", 50000), "http://192.168.1.50:8000", WRITE),
    # desde el mismo equipo pero a la ip de la red, el cliente tambien es esa ip
    (("192.168.1.50", 50000), "http://127.0.0.1:8000", WRITE),
    # cliente local con otro nombre en Host, por ejemplo una pagina con dns falso
    (("127.0.0.1", 50000), "http://192.168.1.50:8000", WRITE),
    (("127.0.0.1", 50000), "http://localhost:8000", WRITE),
    (("::1", 50000), "http://[::1]:8000", WRITE),
    # sin la cabecera, como un formulario de otra pagina
    (("127.0.0.1", 50000), "http://127.0.0.1:8000", {}),
])
def test_stop_is_refused_from_anywhere_else(tmp_path, address, base_url, headers):
    calls = []
    response = client(tmp_path, calls, address, base_url).post("/api/cerrar", headers=headers)
    assert response.status_code == 403 and calls == []


def test_stop_is_refused_from_a_browser_page_even_on_this_computer(tmp_path):
    calls = []
    response = client(tmp_path, calls).post("/api/cerrar", headers={**WRITE, "Origin": "http://127.0.0.1:8000"})
    assert response.status_code == 403 and calls == []


def test_stop_only_answers_post(tmp_path):
    calls = []
    assert client(tmp_path, calls).get("/api/cerrar").status_code == 405
    assert calls == []


def test_without_a_stop_callback_there_is_no_route(tmp_path):
    response = client(tmp_path, [], on_stop=False).post("/api/cerrar", headers=WRITE)
    assert response.status_code in (404, 405)


def test_the_interface_never_calls_the_stop_route():
    sources = [path for path in (settings.BASE_DIR / "frontend").rglob("*")
               if path.is_file() and path.suffix in (".js", ".jsx", ".html")
               and "node_modules" not in path.parts]
    assert sources
    assert not [path for path in sources if "api/cerrar" in path.read_text(encoding="utf-8", errors="replace")]


# --- uvicorn real: el pedido cierra de forma ordenada y sale con el codigo propio ---

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_a_real_stop_request_runs_the_shutdown_copy_and_returns_the_stop_code(tmp_path):
    events = []

    class Backup:
        def start(self):
            events.append("respaldo inicia")

        def stop(self):
            events.append("respaldo al cerrar")

    port = free_port()
    stop = iniciar_servidor.StopRequest()
    dist = tmp_path / "dist"
    dist.mkdir()
    app = create_app(Pipeline(events), dist_dir=dist, backup=Backup(), on_stop_request=stop)
    result = {}
    thread = threading.Thread(target=lambda: result.update(code=iniciar_servidor.serve(
        app, stop, host="127.0.0.1", port=port, log_level="warning",
        timeout_graceful_shutdown=settings.SERVER_GRACEFUL_SHUTDOWN_SECONDS)))
    thread.start()
    deadline = time.monotonic() + 10
    while "respaldo inicia" not in events and time.monotonic() < deadline:
        time.sleep(0.05)
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/cerrar", method="POST", headers=WRITE, data=b"")
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=5) as response:
        assert json.loads(response.read()) == {"cerrando": True}
    thread.join(10)
    assert not thread.is_alive() and time.monotonic() - started < 3
    assert result["code"] == settings.STOP_EXIT_CODE
    assert events == ["pipeline inicia", "respaldo inicia", "pipeline se detiene", "respaldo al cerrar"]


def test_a_busy_port_returns_the_same_code_as_uvicorn_run(tmp_path):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        dist = tmp_path / "dist"
        dist.mkdir()
        stop = iniciar_servidor.StopRequest()
        app = create_app(Pipeline(), dist_dir=dist, on_stop_request=stop)
        # uvicorn sale con el mismo codigo que daba uvicorn.run, el supervisor lo reinicia como una caida
        with pytest.raises(SystemExit) as error:
            iniciar_servidor.serve(app, stop, host="127.0.0.1", port=port, log_level="critical")
    assert error.value.code == settings.SERVER_STARTUP_FAILURE_EXIT_CODE == 3


# --- detener_demo.bat ---

def test_stop_script_asks_for_the_orderly_stop_before_forcing_it():
    text = (settings.BASE_DIR / "detener_demo.bat").read_text(encoding="utf-8")
    ask = text.index("/api/cerrar")
    force = text.index("taskkill.exe")
    assert ask < force
    line = text[text.rfind("\n", 0, ask):text.find("\n", ask)]
    assert "http://127.0.0.1:" in line and settings.ADMIN_HEADER in line
    # el pedido espera como maximo 2 s y el cierre ordenado 6 s, despues sigue el cierre a la fuerza de siempre
    assert "-TimeoutSec 2" in line and "AddSeconds(6)" in line and "catch" in line
    assert settings.SERVER_GRACEFUL_SHUTDOWN_SECONDS + settings.BACKUP_SHUTDOWN_LIMIT_SECONDS < 6
