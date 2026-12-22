import logging
import re
import socket
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from backend import arranque
from backend.api.app import create_app
from backend.api.fuente import FontError
from backend.arranque import StartupError, preflight, validate_classes
from config import settings
from scripts import iniciar_servidor

CLASSES = ["cisne_de_cuello_negro", "tagua_comun", "queltehue", "loica", "martin_pescador", "chucao"]


# --- coherencia de clases ---

def test_matching_classes_pass_in_any_order():
    assert validate_classes(CLASSES, list(reversed(CLASSES))) is None
    # el orden no importa, pero una clase de menos si
    with pytest.raises(StartupError, match="Solo en el modelo"):
        validate_classes(CLASSES, list(reversed(CLASSES))[1:])


def test_difference_in_classes_names_both_sides():
    with pytest.raises(StartupError) as error:
        validate_classes(CLASSES[:-1] + ["ave_nueva"], CLASSES)
    assert "ave_nueva" in str(error.value) and "chucao" in str(error.value)


# --- revisión previa ---

@pytest.fixture
def ready(monkeypatch, tmp_path):
    db = tmp_path / "datos.db"
    model = tmp_path / "modelo.pt"
    db.write_bytes(b"")
    model.write_bytes(b"")
    monkeypatch.setattr(settings, "DB_PATH", db)
    monkeypatch.setattr(settings, "MODEL_PATH", model)
    return {settings.VIDEO_SOURCE_ENV: "origen de prueba"}


def test_preflight_returns_the_video_source(ready):
    assert preflight(ready) == "origen de prueba"


def test_preflight_names_the_missing_variable_without_showing_values(ready):
    with pytest.raises(StartupError, match=settings.VIDEO_SOURCE_ENV):
        preflight({})


def test_preflight_requires_the_database(ready, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "no_existe.db")
    with pytest.raises(StartupError, match="base de datos"):
        preflight(ready)


def test_preflight_requires_the_model(ready, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "MODEL_PATH", tmp_path / "no_existe.pt")
    with pytest.raises(StartupError, match="modelo"):
        preflight(ready)


def test_preflight_refuses_to_start_when_the_font_fails(ready, monkeypatch):
    def broken():
        raise FontError("La fuente de las etiquetas no dibuja la letra í")

    monkeypatch.setattr(arranque, "check_font", broken)
    with pytest.raises(StartupError, match="no dibuja la letra"):
        preflight(ready)


def test_preflight_refuses_to_start_with_an_invalid_image_size(ready, monkeypatch):
    size, error = settings.resolve_image_size({settings.IMAGE_SIZE_ENV: "1000"})
    monkeypatch.setattr(settings, "IMAGE_SIZE_ERROR", error)
    with pytest.raises(StartupError, match=settings.IMAGE_SIZE_ENV):
        preflight(ready)


def test_server_exits_with_the_config_error_code_on_an_invalid_image_size(monkeypatch, capsys):
    _, error = settings.resolve_image_size({settings.IMAGE_SIZE_ENV: "abc"})
    monkeypatch.setattr(settings, "IMAGE_SIZE_ERROR", error)
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    assert iniciar_servidor.main() == settings.CONFIG_ERROR_EXIT_CODE
    assert settings.IMAGE_SIZE_ENV in capsys.readouterr().err


# --- script de arranque ---

@pytest.fixture(autouse=True)
def no_real_backup(monkeypatch):
    # el arranque no debe copiar la base real de la carpeta de datos durante las pruebas
    def done(kind):
        event = threading.Event()
        event.set()
        return event

    monkeypatch.setattr(iniciar_servidor, "start_backup", done)

def test_server_logs_the_image_size_in_use(monkeypatch, capsys):
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: "origen")
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: "app")
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: 0)
    monkeypatch.setattr(settings, "IMAGE_SIZE", 1280)
    assert iniciar_servidor.main() == 0
    assert "imgsz: 1280" in capsys.readouterr().err


def test_server_listens_only_on_the_local_address(monkeypatch):
    calls = {}
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: "origen")
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: "app")
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: calls.update(app=app, **kwargs) or 0)
    # Sin la variable del modo red, sin importar lo que haya en la consola donde se corra la prueba
    monkeypatch.setattr(settings, "LISTEN_HOST", settings.resolve_listen_host({}))
    assert iniciar_servidor.main() == 0
    assert calls["host"] == "127.0.0.1" == settings.HOST
    assert calls["port"] == settings.PORT
    assert calls["access_log"] is False


def test_server_listens_on_the_network_only_in_network_mode_and_says_so(monkeypatch, capsys):
    calls = {}
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: "origen")
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: "app")
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: calls.update(app=app, **kwargs) or 0)
    monkeypatch.setattr(settings, "LISTEN_HOST", settings.resolve_listen_host({settings.NETWORK_ENV: "1"}))
    assert iniciar_servidor.main() == 0
    assert calls["host"] == "0.0.0.0" and calls["port"] == settings.PORT
    assert "Modo red" in capsys.readouterr().err


def server_arguments(monkeypatch):
    calls = {}
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: "origen")
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: "app")
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: calls.update(kwargs) or 0)
    assert iniciar_servidor.main() == 0
    return calls


def test_server_does_not_trust_forwarded_headers(monkeypatch):
    assert server_arguments(monkeypatch).get("proxy_headers") is False


def test_x_forwarded_for_cannot_change_the_client_address(monkeypatch):
    # uvicorn real con los mismos argumentos que usa el servidor, una consulta local con X-Forwarded-For
    kwargs = server_arguments(monkeypatch)
    kwargs.update(host="127.0.0.1", log_config=None)
    seen = []

    async def echo(scope, receive, send):
        if scope["type"] != "http":
            return
        seen.append(scope["client"][0])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        kwargs["port"] = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(echo, **kwargs))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    request = urllib.request.Request(f"http://127.0.0.1:{kwargs['port']}/", headers={"X-Forwarded-For": "10.0.0.9"})
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 200
    server.should_exit = True
    thread.join(10)
    assert seen == ["127.0.0.1"]


class HealthOnlyPipeline:
    def start(self):
        pass

    def stop(self):
        pass

    def health(self):
        return {}


def request_to_a_real_server(tmp_path, access_log):
    # Servidor real de uvicorn en un hilo, sin la configuración de logs propia de uvicorn para que caplog los vea
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app = create_app(HealthOnlyPipeline(), db_path=tmp_path / "x.db", dist_dir=tmp_path)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=access_log,
                                           log_config=None, log_level="info"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/salud", timeout=5) as response:
        assert response.status == 200
    server.should_exit = True
    thread.join(10)


@pytest.fixture
def restore_uvicorn_access_logger():
    logger = logging.getLogger("uvicorn.access")
    saved = (list(logger.handlers), logger.propagate, logger.level)
    yield
    logger.handlers, logger.propagate = saved[0], saved[1]
    logger.setLevel(saved[2])


def test_with_access_log_on_each_request_leaves_a_line(tmp_path, caplog, restore_uvicorn_access_logger):
    # Control: así se vería sin la opción
    with caplog.at_level(logging.INFO):
        request_to_a_real_server(tmp_path, access_log=True)
    assert "GET /api/salud" in caplog.text


def test_with_access_log_off_requests_leave_no_line_but_server_messages_stay(
        tmp_path, caplog, restore_uvicorn_access_logger):
    with caplog.at_level(logging.INFO):
        request_to_a_real_server(tmp_path, access_log=False)
    assert "GET /api/salud" not in caplog.text
    assert "Started server process" in caplog.text and "Uvicorn running" in caplog.text


def test_startup_error_prints_the_reason_and_exits_with_the_configuration_code(monkeypatch, capsys):
    def failing():
        raise StartupError("Falta la variable de entorno de prueba")

    monkeypatch.setattr(iniciar_servidor, "preflight", failing)
    called = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: called.append(True))
    assert iniciar_servidor.main() == settings.CONFIG_ERROR_EXIT_CODE == 2
    assert "Falta la variable de entorno de prueba" in capsys.readouterr().err
    assert called == []


def test_only_the_network_constant_in_settings_mentions_all_interfaces():
    # El modo red es opcional y vive solo en config/settings.py. Ningún otro archivo escribe esa dirección
    for folder in ("backend", "scripts", "config"):
        for path in (settings.BASE_DIR / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if path.name == "settings.py":
                assert text.count("0.0.0.0") == 1 and 'NETWORK_HOST = "0.0.0.0"' in text
                continue
            assert not re.search(r"0\.0\.0\.0|host\s*=\s*[\"']::", text), path.name


def test_the_server_start_never_writes_the_host_by_hand():
    text = (settings.BASE_DIR / "scripts" / "iniciar_servidor.py").read_text(encoding="utf-8")
    assert "host=settings.LISTEN_HOST" in text


def test_preflight_refuses_to_start_with_an_invalid_rotation(ready, monkeypatch):
    _, error = settings.resolve_rotation({settings.ROTATION_ENV: "3"})
    monkeypatch.setattr(settings, "ROTATION_ERROR", error)
    with pytest.raises(StartupError, match=settings.ROTATION_ENV):
        preflight(ready)


def test_server_exits_with_the_config_error_code_on_an_invalid_rotation(monkeypatch, capsys):
    _, error = settings.resolve_rotation({settings.ROTATION_ENV: "abc"})
    monkeypatch.setattr(settings, "ROTATION_ERROR", error)
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    assert iniciar_servidor.main() == settings.CONFIG_ERROR_EXIT_CODE
    assert settings.ROTATION_ENV in capsys.readouterr().err


def test_server_logs_the_rotation_in_use(monkeypatch, capsys):
    monkeypatch.setattr(iniciar_servidor, "preflight", lambda: "origen")
    monkeypatch.setattr(iniciar_servidor, "build_pipeline", lambda source: object())
    monkeypatch.setattr(iniciar_servidor, "create_app", lambda pipeline, **kwargs: "app")
    monkeypatch.setattr(iniciar_servidor, "serve", lambda app, stop, **kwargs: 0)
    monkeypatch.setattr(settings, "ROTATION_SECONDS", 10)
    assert iniciar_servidor.main() == 0
    assert "rotacion de la ficha: 10 s" in capsys.readouterr().err
