import http.server
import io
import json
import logging
import socket
import threading
import time

import pytest

from backend.procesos import CREATE_SUSPENDED
from config import settings
from scripts import supervisor as supervisor_module
from scripts.supervisor import Supervisor, build_environment, evaluate_health, fetch_health, restart_delay

GOOD = {"segundos_desde_ultimo_cuadro": 0.3, "segundos_desde_ultima_inferencia": 0.2}
STUCK = {"segundos_desde_ultimo_cuadro": 0.3, "segundos_desde_ultima_inferencia": 120.0}


class FakeProc:
    def __init__(self, rig, spec, kwargs):
        self.pid = 1000 + len(rig.launches)
        self.started = rig.now
        self.spec = spec
        self.kwargs = kwargs
        self.stdout = io.StringIO(spec.get("output", ""))
        self._rig = rig

    def poll(self):
        lives = self.spec.get("lives")
        if lives is not None and self._rig.now - self.started >= lives:
            return self.spec["code"]
        return None


class Rig:
    # Reloj y procesos simulados: dormir adelanta el reloj, así las pruebas no esperan de verdad
    def __init__(self, limit=100000, script=(), results=()):
        self.now = 0.0
        self.limit = limit
        self.stop = threading.Event()
        self.script = list(script)
        self.results = list(results)
        self.launches = []
        self.kills = []
        self.probe_times = []
        self.environments = 0
        self.events = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        if self.now >= self.limit:
            self.stop.set()

    def popen(self, command, **kwargs):
        spec = self.script[len(self.launches)] if len(self.launches) < len(self.script) else {}
        proc = FakeProc(self, spec, {"command": command, **kwargs})
        self.launches.append(proc)
        return proc

    def kill(self, pid):
        self.kills.append((pid, self.now))

    def probe(self):
        self.probe_times.append(self.now)
        item = self.results.pop(0) if self.results else GOOD
        if isinstance(item, Exception):
            raise item
        return item

    def environment(self):
        self.environments += 1
        return {"MARCA": str(self.environments)}

    def supervisor(self, job=None):
        return Supervisor(["servidor"], self.environment, probe=self.probe, popen=self.popen, kill=self.kill,
                          clock=self.clock, sleep=self.sleep, stop_event=self.stop, job=job,
                          resume=lambda pid: self.events.append(("resume", pid)))

    def starts(self):
        return [proc.started for proc in self.launches]

    def restart_kills(self):
        # Termina el servidor al llegar al límite de la prueba, eso no cuenta como reinicio
        return [kill for kill in self.kills if kill[1] < self.limit]


# --- lectura de la salud ---

def test_healthy_when_frames_and_inference_are_recent():
    assert evaluate_health(GOOD)[0] is True


def test_stuck_when_frames_arrive_but_inference_does_not_advance():
    assert evaluate_health(STUCK)[0] is False


def test_stuck_when_frames_arrive_and_inference_never_ran():
    assert evaluate_health({"segundos_desde_ultimo_cuadro": 1.0, "segundos_desde_ultima_inferencia": None})[0] is False


@pytest.mark.parametrize("frame_age", [None, settings.HEALTH_FRAME_RECENT_SECONDS + 0.1, 500])
def test_not_restarted_when_the_video_source_is_down(frame_age):
    payload = {"segundos_desde_ultimo_cuadro": frame_age, "segundos_desde_ultima_inferencia": 500}
    assert evaluate_health(payload)[0] is True


def test_inference_limit_is_inclusive():
    ok = {"segundos_desde_ultimo_cuadro": 1, "segundos_desde_ultima_inferencia": settings.HEALTH_INFERENCE_STALE_SECONDS}
    assert evaluate_health(ok)[0] is True


def test_restart_delays_grow_and_then_repeat_the_last_one():
    assert [restart_delay(n) for n in range(6)] == [5, 10, 30, 60, 60, 60]


# --- consulta real por HTTP a un servidor local de prueba ---

def serve_json(payload):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/api/salud"
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_fetch_health_reads_the_endpoint(monkeypatch):
    server = serve_json(GOOD)
    monkeypatch.setattr(settings, "PORT", server.server_address[1])
    try:
        assert fetch_health() == GOOD
    finally:
        server.shutdown()
        server.server_close()


def test_fetch_health_fails_when_nothing_is_listening(monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        free_port = sock.getsockname()[1]
    monkeypatch.setattr(settings, "PORT", free_port)
    with pytest.raises(OSError):
        fetch_health()


# --- arranque y revisión de salud ---

def test_server_is_started_with_the_command_environment_and_merged_output():
    rig = Rig(limit=5)
    rig.supervisor().run()
    kwargs = rig.launches[0].kwargs
    assert kwargs["command"] == ["servidor"]
    assert kwargs["env"] == {"MARCA": "1"}
    assert kwargs["cwd"] == settings.BASE_DIR
    assert kwargs["stderr"] == supervisor_module.subprocess.STDOUT


def test_health_is_not_checked_during_the_first_60_seconds_and_then_every_15():
    rig = Rig(limit=130)
    rig.supervisor().run()
    assert settings.HEALTH_STARTUP_GRACE_SECONDS == 60
    assert rig.probe_times == [60, 75, 90, 105, 120]


def test_no_health_check_when_the_server_ends_before_60_seconds():
    rig = Rig(script=[{"lives": 20, "code": 3}], limit=24)
    rig.supervisor().run()
    assert rig.probe_times == []


def test_three_failed_checks_in_a_row_restart_the_server():
    rig = Rig(results=[STUCK, STUCK, STUCK], limit=100)
    rig.supervisor().run()
    assert rig.probe_times[:3] == [60, 75, 90]
    assert rig.restart_kills() == [(1000, 90)]
    assert rig.starts() == [0, 95]


def test_a_good_check_resets_the_failure_count():
    rig = Rig(results=[STUCK, STUCK, GOOD, STUCK, STUCK, GOOD], limit=170)
    rig.supervisor().run()
    assert rig.restart_kills() == []
    assert len(rig.launches) == 1


def test_no_response_counts_as_a_failed_check_and_hides_the_error_text(caplog):
    error = ConnectionRefusedError("http://usuario:clave99@camara.test no responde")
    rig = Rig(results=[error, error, error], limit=100)
    with caplog.at_level(logging.INFO):
        rig.supervisor().run()
    assert rig.restart_kills() == [(1000, 90)]
    assert "ConnectionRefusedError" in caplog.text
    assert "clave99" not in caplog.text and "camara.test" not in caplog.text


# --- reinicio tras una caída ---

def test_waits_5_10_30_60_60_between_consecutive_crashes():
    rig = Rig(script=[{"lives": 20, "code": 3}] * 6, limit=300)
    rig.supervisor().run()
    assert rig.starts() == [0, 25, 55, 105, 185, 265]


def test_after_a_stable_run_the_backoff_starts_again_at_5_seconds():
    script = [{"lives": 20, "code": 3}, {"lives": 20, "code": 3}, {"lives": 400, "code": 3}, {}]
    rig = Rig(script=script, limit=470)
    rig.supervisor().run()
    assert rig.starts() == [0, 25, 55, 460]


def test_configuration_error_code_waits_5_minutes(caplog):
    rig = Rig(script=[{"lives": 10, "code": settings.CONFIG_ERROR_EXIT_CODE}], limit=320)
    with caplog.at_level(logging.INFO):
        rig.supervisor().run()
    assert rig.starts() == [0, 310]
    assert settings.CONFIG_ERROR_EXIT_CODE == 2 and settings.CONFIG_ERROR_WAIT_SECONDS == 300
    assert "error de configuración" in caplog.text


def test_only_the_configuration_error_code_gets_the_long_wait():
    rig = Rig(script=[{"lives": 10, "code": settings.CONFIG_ERROR_EXIT_CODE}] * 2, limit=700)
    rig.supervisor().run()
    assert rig.starts() == [0, 310, 620]


@pytest.mark.parametrize("code", [1, 3, 15, -1])
def test_any_other_crash_right_after_starting_uses_the_short_waits(code):
    rig = Rig(script=[{"lives": 10, "code": code}] * 4, limit=100)
    rig.supervisor().run()
    assert rig.starts() == [0, 15, 35, 75]


def test_short_waits_are_not_reset_by_a_crash_right_after_starting_with_code_1():
    rig = Rig(script=[{"lives": 5, "code": 1}] * 5, limit=150)
    rig.supervisor().run()
    assert rig.starts() == [0, 10, 25, 60, 125]


def test_code_1_after_running_a_while_is_a_normal_crash():
    rig = Rig(script=[{"lives": 100, "code": 1}], limit=120)
    rig.supervisor().run()
    assert rig.starts() == [0, 105]


def test_exit_code_0_is_also_restarted():
    rig = Rig(script=[{"lives": 30, "code": 0}], limit=50)
    rig.supervisor().run()
    assert rig.starts() == [0, 35]


def test_environment_is_built_again_on_every_start():
    rig = Rig(script=[{"lives": 20, "code": 3}], limit=40)
    rig.supervisor().run()
    assert [proc.kwargs["env"] for proc in rig.launches] == [{"MARCA": "1"}, {"MARCA": "2"}]


# --- grupo de cierre automático ---

class FakeJob:
    def __init__(self, rig, fail=False):
        self.rig = rig
        self.fail = fail

    def add(self, pid):
        if self.fail:
            raise OSError("sin permiso")
        self.rig.events.append(("add", pid))


def test_server_is_created_suspended_added_to_the_group_and_then_resumed():
    rig = Rig(limit=3)
    rig.supervisor(job=FakeJob(rig)).run()
    assert rig.launches[0].kwargs["creationflags"] == CREATE_SUSPENDED
    assert rig.events == [("add", 1000), ("resume", 1000)]


def test_without_a_group_the_server_is_not_created_suspended():
    rig = Rig(limit=3)
    rig.supervisor().run()
    assert "creationflags" not in rig.launches[0].kwargs
    assert rig.events == []


def test_if_the_group_fails_the_server_still_runs_and_the_error_is_logged(caplog):
    rig = Rig(limit=3)
    with caplog.at_level(logging.ERROR):
        rig.supervisor(job=FakeJob(rig, fail=True)).run()
    assert rig.events == [("resume", 1000)]
    assert "No se pudo agrupar" in caplog.text


def test_every_restart_is_added_to_the_group():
    rig = Rig(script=[{"lives": 5, "code": 3}], limit=20)
    rig.supervisor(job=FakeJob(rig)).run()
    assert rig.events == [("add", 1000), ("resume", 1000), ("add", 1001), ("resume", 1001)]


# --- detener ---

def test_stopping_ends_the_server_and_does_not_restart_it():
    rig = Rig(limit=30)
    rig.supervisor().run()
    assert rig.kills == [(1000, 30)]
    assert len(rig.launches) == 1


def test_stopping_while_waiting_to_restart_does_not_start_again():
    rig = Rig(script=[{"lives": 20, "code": 3}], limit=22)
    rig.supervisor().run()
    assert len(rig.launches) == 1


def test_keyboard_interrupt_ends_the_server(monkeypatch):
    rig = Rig()
    supervisor = rig.supervisor()

    def interrupt(seconds):
        raise KeyboardInterrupt

    supervisor._sleep = interrupt
    with pytest.raises(KeyboardInterrupt):
        supervisor.run()
    assert [pid for pid, _ in rig.kills] == [1000]


# --- registros ---

def test_server_output_is_logged_without_urls(caplog):
    output = "Video disponible: http http://usuario:clave99@camara.test:8080/video\nServidor listo\n"
    rig = Rig(script=[{"lives": 5, "code": 3, "output": output}], limit=8)
    with caplog.at_level(logging.INFO):
        rig.supervisor().run()
    assert "Servidor listo" in caplog.text
    assert "clave99" not in caplog.text and "camara.test" not in caplog.text
    assert "<url oculta>" in caplog.text


def test_supervisor_messages_never_include_the_command_or_addresses(caplog):
    rig = Rig(script=[{"lives": 20, "code": 3}], limit=40)
    with caplog.at_level(logging.INFO):
        rig.supervisor().run()
    assert "servidor" not in [record.getMessage() for record in caplog.records]
    assert "://" not in caplog.text


def test_build_environment_keeps_the_current_one_and_forces_utf8(monkeypatch):
    monkeypatch.setattr(supervisor_module, "load_source", lambda: None)
    monkeypatch.setenv("VARIABLE_DE_PRUEBA", "valor")
    environment = build_environment()
    assert environment["VARIABLE_DE_PRUEBA"] == "valor"
    assert environment["PYTHONIOENCODING"] == "utf-8" and environment["PYTHONUNBUFFERED"] == "1"


def test_real_time_is_not_used_in_these_tests():
    started = time.monotonic()
    Rig(script=[{"lives": 20, "code": 3}] * 6, limit=300).supervisor().run()
    assert time.monotonic() - started < 2
