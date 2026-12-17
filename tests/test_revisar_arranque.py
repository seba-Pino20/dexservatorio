import io
import json
import os
import socket
import subprocess
import sys

import pytest

from config import settings
from scripts import revisar_arranque as check


def test_free_port_gives_0_and_no_message():
    assert check.check_port(is_open=lambda host, port: False) == (check.FREE, "")


def test_port_used_by_this_program_gives_3():
    code, message = check.check_port(is_open=lambda h, p: True, is_ours=lambda url: True)
    assert code == check.OURS and message == "El servidor ya esta corriendo."


def test_port_used_by_another_program_names_it_and_says_what_to_do():
    code, message = check.check_port(port=8000, is_open=lambda h, p: True, is_ours=lambda url: False,
                                     owner=lambda port: "nginx.exe (PID 42)")
    assert code == check.OTHER
    assert message == "El puerto 8000 esta ocupado por nginx.exe (PID 42). Cierre ese programa o reinicie el PC y ejecute de nuevo."


def test_port_used_by_an_unknown_program_still_explains():
    _, message = check.check_port(port=8000, is_open=lambda h, p: True, is_ours=lambda url: False, owner=lambda port: "")
    assert message.startswith("El puerto 8000 esta ocupado por otro programa.")


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_only_our_health_answer_counts_as_ours():
    ours = {"ultimo_cuadro_utc": None, "ultima_inferencia_utc": None,
            "segundos_desde_ultimo_cuadro": None, "segundos_desde_ultima_inferencia": None}
    assert check.answers_like_us("u", opener=lambda url, timeout: Reply(json.dumps(ours).encode()))
    assert not check.answers_like_us("u", opener=lambda url, timeout: Reply(b'{"status": "ok"}'))
    assert not check.answers_like_us("u", opener=lambda url, timeout: Reply(b"<html>otra pagina</html>"))

    def not_found(url, timeout):
        raise OSError("404")

    assert not check.answers_like_us("u", opener=not_found)


def test_cause_prefers_the_latest_clear_line():
    lines = [
        "2026-12-08 10:00:00,000 INFO servidor No se puede iniciar el servidor: falta el modelo",
        "2026-12-08 10:00:05,000 INFO servidor RuntimeError: CUDA error: no kernel image is available",
    ]
    assert check.find_cause(lines) == "RuntimeError: CUDA error: no kernel image is available"
    assert check.find_cause(lines[:1]) == "No se puede iniciar el servidor: falta el modelo"


def test_cause_translates_the_busy_port_of_windows_and_linux():
    for line in ("INFO servidor ERROR:    [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8000)",
                 "INFO servidor ERROR:    [Errno 98] Address already in use"):
        assert check.find_cause([line], port=8000).startswith("El puerto 8000 esta ocupado por otro programa.")


def test_cause_is_empty_when_the_log_says_nothing_useful(tmp_path):
    assert check.find_cause(["INFO supervisor Servidor iniciado (pid 1)"]) == ""
    assert check.read_tail(tmp_path / "no_existe.log") == []


def test_log_path_is_the_one_the_supervisor_writes():
    assert check.log_path() == settings.USER_DATA_DIR / "logs" / "supervisor.log"


@pytest.fixture
def busy_port():
    # ocupa el puerto del programa con un servidor que no es el nuestro, si esta libre
    if check.port_open(settings.HOST, settings.PORT):
        pytest.skip("el puerto ya esta en uso, por ejemplo por una demostracion abierta")
    server = socket.socket()
    server.bind((settings.HOST, settings.PORT))
    server.listen()
    yield
    server.close()


def test_main_names_this_python_when_it_holds_the_port(busy_port, capsys):
    assert check.main(["puerto"]) == check.OTHER
    out = capsys.readouterr().out
    assert "esta ocupado por python" in out.lower() and "PID %d" % os.getpid() in out


def test_demo_stops_in_one_line_when_another_program_holds_the_port(busy_port):
    env = {**os.environ, "DEXSERVATORIO_SIN_NAVEGADOR": "1"}
    env.pop("NoDefaultCurrentDirectoryInExePath", None)
    result = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "iniciar_demo.bat")], cwd=settings.BASE_DIR, env=env,
                            capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    assert result.returncode == 1, result.stdout
    assert "El puerto %d esta ocupado por" % settings.PORT in result.stdout
    assert "Iniciando el supervisor" not in result.stdout and "ya esta corriendo" not in result.stdout


def test_main_cause_prints_the_cause_and_the_log(tmp_path, monkeypatch, capsys):
    log = tmp_path / "supervisor.log"
    log.write_text("x INFO servidor No se puede iniciar el servidor: base rota\n", encoding="utf-8")
    monkeypatch.setattr(check, "log_path", lambda: log)
    assert check.main(["causa"]) == 0
    out = capsys.readouterr().out
    assert "Causa: No se puede iniciar el servidor: base rota" in out and str(log) in out


def test_checker_runs_as_a_module_with_the_venv_python():
    result = subprocess.run([sys.executable, "-m", "scripts.revisar_arranque", "causa"], cwd=settings.BASE_DIR,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and "Log completo:" in result.stdout
