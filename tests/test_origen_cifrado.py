import logging
import os
import sys

import pytest

from backend import origen_cifrado
from backend.origen_cifrado import SourceError, decrypt, encrypt, load_source, save_source
from config import settings
from scripts import configurar_origen, supervisor

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI solo existe en Windows")

SECRET = "http://demo_user:clave99@camara.test:8080/video"


# --- cifrado ---

def test_roundtrip_with_dpapi():
    assert decrypt(encrypt(SECRET.encode())) == SECRET.encode()


def test_encrypted_blob_does_not_contain_the_text():
    blob = encrypt(SECRET.encode())
    for piece in (b"clave99", b"camara.test", b"demo_user", "clave99".encode("utf-16-le")):
        assert piece not in blob


def test_same_text_gives_different_blobs_because_of_the_random_salt():
    assert encrypt(b"origen") != encrypt(b"origen")


def test_wrong_extra_data_cannot_decrypt():
    blob = encrypt(b"origen", entropy=b"uno")
    with pytest.raises(SourceError):
        decrypt(blob, entropy=b"otro")


def test_tampered_blob_cannot_decrypt():
    blob = bytearray(encrypt(b"origen"))
    blob[len(blob) // 2] ^= 0xFF
    with pytest.raises(SourceError):
        decrypt(bytes(blob))


def test_random_bytes_cannot_decrypt():
    with pytest.raises(SourceError):
        decrypt(b"esto no es un archivo cifrado")


# --- archivo ---

def test_save_and_load_a_source_with_accents(tmp_path):
    path = tmp_path / "datos" / "origen.bin"
    save_source("  data/videos/cisne ñandú.mp4  ", path)
    assert path.is_file()
    assert b"cisne" not in path.read_bytes()
    assert load_source(path) == "data/videos/cisne ñandú.mp4"


def test_missing_file_means_no_saved_source(tmp_path):
    assert load_source(tmp_path / "no_existe.bin") is None


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_source_is_rejected(tmp_path, text):
    with pytest.raises(SourceError):
        save_source(text, tmp_path / "origen.bin")
    assert not (tmp_path / "origen.bin").exists()


def test_unreadable_file_gives_an_error_that_does_not_show_content(tmp_path):
    path = tmp_path / "origen.bin"
    path.write_bytes(b"clave99 en texto plano")
    with pytest.raises(SourceError) as error:
        load_source(path)
    assert "clave99" not in str(error.value)


def test_default_path_is_outside_the_repository():
    assert settings.BASE_DIR not in settings.ENCRYPTED_SOURCE_PATH.parents
    assert settings.ENCRYPTED_SOURCE_PATH.name == "origen.bin"


def test_saved_origin_goes_to_the_folder_chosen_with_the_data_variable(tmp_path):
    import subprocess

    env = {**os.environ, settings.DATA_DIR_ENV: str(tmp_path / "datos")}
    code = "from scripts.configurar_origen import main\nraise SystemExit(main([], ask=lambda p: 'data/videos/x.mp4'))"
    result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True,
                            text=True)
    assert result.returncode == 0, result.stderr
    saved = tmp_path / "datos" / "origen.bin"
    assert saved.is_file() and b"x.mp4" not in saved.read_bytes()
    status = subprocess.run([sys.executable, "-m", "scripts.configurar_origen", "--estado"], cwd=settings.BASE_DIR,
                            env=env, capture_output=True, text=True)
    assert "archivo de video" in status.stdout


def test_module_source_has_no_address_or_credential():
    text = open(origen_cifrado.__file__, encoding="utf-8").read()
    assert "://" not in text and "Users" not in text


# --- script de configuración ---

@pytest.fixture
def saved_path(tmp_path, monkeypatch):
    path = tmp_path / "origen.bin"
    monkeypatch.setattr(settings, "ENCRYPTED_SOURCE_PATH", path)
    return path


def test_script_saves_the_source_encrypted_and_never_prints_it(saved_path, capsys):
    code = configurar_origen.main([], ask=lambda prompt: SECRET)
    output = capsys.readouterr()
    assert code == 0
    assert load_source(saved_path) == SECRET
    for text in (output.out, output.err):
        assert "clave99" not in text and "camara.test" not in text and "demo_user" not in text
    assert "flujo MJPEG por HTTP" in output.out


@pytest.mark.parametrize("text, kind", [
    ("rtsp://admin:clave99@camara.test/stream", "flujo RTSP"),
    ("data/videos/demo_aves_v2.mp4", "archivo de video"),
])
def test_script_reports_only_the_type(saved_path, capsys, text, kind):
    configurar_origen.main([], ask=lambda prompt: text)
    out = capsys.readouterr().out
    assert kind in out and "clave99" not in out


def test_script_status_shows_only_the_type_or_none(saved_path, capsys):
    assert configurar_origen.main(["--estado"]) == 0
    assert "ninguno" in capsys.readouterr().out
    configurar_origen.main([], ask=lambda prompt: SECRET)
    capsys.readouterr()
    assert configurar_origen.main(["--estado"]) == 0
    out = capsys.readouterr().out
    assert "flujo MJPEG por HTTP" in out and "camara.test" not in out and "clave99" not in out


def test_script_does_not_save_an_empty_source(saved_path, capsys):
    assert configurar_origen.main([], ask=lambda prompt: "  ") == 1
    assert not saved_path.exists()
    assert "vacío" in capsys.readouterr().err


def test_script_asks_without_echo_by_default():
    import getpass
    import inspect
    assert inspect.signature(configurar_origen.main).parameters["ask"].default is getpass.getpass


# --- supervisor ---

def test_supervisor_gives_the_saved_source_only_to_the_server_environment(saved_path, monkeypatch, caplog):
    monkeypatch.delenv(settings.VIDEO_SOURCE_ENV, raising=False)
    save_source(SECRET, saved_path)
    with caplog.at_level(logging.INFO):
        environment = supervisor.build_environment()
    assert environment[settings.VIDEO_SOURCE_ENV] == SECRET
    assert settings.VIDEO_SOURCE_ENV not in __import__("os").environ
    assert "clave99" not in caplog.text and "camara.test" not in caplog.text


def test_saved_source_has_priority_over_the_environment_variable(saved_path, monkeypatch):
    monkeypatch.setenv(settings.VIDEO_SOURCE_ENV, "otro.mp4")
    save_source("guardado.mp4", saved_path)
    assert supervisor.build_environment()[settings.VIDEO_SOURCE_ENV] == "guardado.mp4"


def test_without_saved_source_the_environment_variable_is_kept(saved_path, monkeypatch):
    monkeypatch.setenv(settings.VIDEO_SOURCE_ENV, "otro.mp4")
    assert supervisor.build_environment()[settings.VIDEO_SOURCE_ENV] == "otro.mp4"


def test_the_demo_flag_ignores_the_saved_source_and_keeps_the_variable(saved_path, monkeypatch, caplog):
    monkeypatch.setenv(settings.VIDEO_SOURCE_ENV, "data/videos/demo_aves_v2.mp4")
    monkeypatch.setenv(settings.IGNORE_STORED_SOURCE_ENV, "1")
    save_source(SECRET, saved_path)
    with caplog.at_level(logging.INFO):
        environment = supervisor.build_environment()
    assert environment[settings.VIDEO_SOURCE_ENV] == "data/videos/demo_aves_v2.mp4"
    assert "clave99" not in caplog.text and "camara.test" not in caplog.text
    assert "Se ignora el origen guardado" in caplog.text


def test_without_the_demo_flag_the_saved_source_still_wins(saved_path, monkeypatch):
    monkeypatch.setenv(settings.VIDEO_SOURCE_ENV, "data/videos/demo_aves_v2.mp4")
    monkeypatch.delenv(settings.IGNORE_STORED_SOURCE_ENV, raising=False)
    save_source("guardado.mp4", saved_path)
    assert supervisor.build_environment()[settings.VIDEO_SOURCE_ENV] == "guardado.mp4"


def test_the_demo_flag_does_not_even_read_a_damaged_saved_source(saved_path, monkeypatch, caplog):
    monkeypatch.setenv(settings.VIDEO_SOURCE_ENV, "data/videos/demo_aves_v2.mp4")
    monkeypatch.setenv(settings.IGNORE_STORED_SOURCE_ENV, "1")
    saved_path.write_bytes("dañado".encode("utf-8"))
    with caplog.at_level(logging.INFO):
        environment = supervisor.build_environment()
    assert environment[settings.VIDEO_SOURCE_ENV] == "data/videos/demo_aves_v2.mp4"
    assert "No se pudo leer el origen" not in caplog.text


def test_unreadable_saved_source_is_logged_without_content_and_not_given(saved_path, monkeypatch, caplog):
    monkeypatch.delenv(settings.VIDEO_SOURCE_ENV, raising=False)
    saved_path.write_bytes(b"clave99 daniado")
    with caplog.at_level(logging.INFO):
        environment = supervisor.build_environment()
    assert settings.VIDEO_SOURCE_ENV not in environment
    assert "No se pudo leer el origen" in caplog.text and "clave99" not in caplog.text
