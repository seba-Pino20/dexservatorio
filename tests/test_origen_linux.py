import os
import stat
from types import SimpleNamespace

import pytest

from backend import origen_cifrado as origen
from config import settings
from scripts import configurar_origen

SECRET = "rtsp://admin:clave123@192.168.1.64:554/Streaming/Channels/101"


def test_windows_keeps_dpapi_and_linux_uses_a_private_file():
    assert origen.uses_dpapi("win32") and not origen.uses_dpapi("linux")
    assert origen.default_path("win32") == settings.ENCRYPTED_SOURCE_PATH
    assert origen.default_path("linux") == settings.PRIVATE_SOURCE_PATH
    assert settings.PRIVATE_SOURCE_PATH.parent == settings.USER_DATA_DIR


def test_private_file_is_outside_the_repository():
    assert settings.BASE_DIR not in settings.PRIVATE_SOURCE_PATH.parents


def test_linux_roundtrip_with_accents_and_no_temporary_left(tmp_path):
    target = tmp_path / "datos" / "origen.txt"
    origen.save_source("  " + SECRET + "/cámara  ", path=target, system="linux")
    assert origen.load_source(path=target, system="linux") == SECRET + "/cámara"
    assert [p.name for p in target.parent.iterdir()] == ["origen.txt"]


def test_linux_without_file_means_no_saved_source(tmp_path):
    assert origen.load_source(path=tmp_path / "no.txt", system="linux") is None


def test_linux_rejects_an_empty_source(tmp_path):
    with pytest.raises(origen.SourceError, match="vacío"):
        origen.save_source("   ", path=tmp_path / "origen.txt", system="linux")
    assert not (tmp_path / "origen.txt").exists()


def test_linux_saving_again_replaces_the_old_source(tmp_path):
    target = tmp_path / "origen.txt"
    origen.save_source("rtsp://uno", path=target, system="linux")
    origen.save_source("rtsp://dos", path=target, system="linux")
    assert origen.load_source(path=target, system="linux") == "rtsp://dos"


def fake_posix(monkeypatch, target, mode, uid=1000):
    monkeypatch.setattr(origen.os, "name", "posix")
    monkeypatch.setattr(origen.os, "geteuid", lambda: 1000, raising=False)
    real_stat = type(target).stat
    monkeypatch.setattr(type(target), "stat", lambda self, *a, **k: SimpleNamespace(st_mode=stat.S_IFREG | mode, st_uid=uid)
                        if self == target else real_stat(self, *a, **k))


def test_linux_refuses_a_file_other_users_can_read(tmp_path, monkeypatch):
    target = tmp_path / "origen.txt"
    target.write_text(SECRET, encoding="utf-8")
    fake_posix(monkeypatch, target, 0o644)
    with pytest.raises(origen.SourceError, match="chmod 600") as error:
        origen.load_source(path=target, system="linux")
    assert "clave123" not in str(error.value)


def test_linux_refuses_a_file_of_another_user(tmp_path, monkeypatch):
    target = tmp_path / "origen.txt"
    target.write_text(SECRET, encoding="utf-8")
    fake_posix(monkeypatch, target, 0o600, uid=0)
    with pytest.raises(origen.SourceError, match="otro usuario"):
        origen.load_source(path=target, system="linux")


def test_linux_accepts_a_file_only_for_its_user(tmp_path, monkeypatch):
    target = tmp_path / "origen.txt"
    target.write_text(SECRET, encoding="utf-8")
    fake_posix(monkeypatch, target, 0o600)
    assert origen.load_source(path=target, system="linux") == SECRET


def test_linux_creates_the_file_with_mode_600(tmp_path, monkeypatch):
    modes = []
    real_open = os.open

    def recording_open(path, flags, mode=0o777, *args, **kwargs):
        modes.append(mode)
        return real_open(path, flags, mode, *args, **kwargs)

    monkeypatch.setattr(origen.os, "open", recording_open)
    origen.save_source(SECRET, path=tmp_path / "origen.txt", system="linux")
    assert modes == [0o600]


def test_linux_script_message_never_shows_the_source(tmp_path, monkeypatch, capsys):
    target = tmp_path / "origen.txt"
    monkeypatch.setattr(configurar_origen, "uses_dpapi", lambda: False)
    monkeypatch.setattr(configurar_origen, "save_source", lambda text: origen.save_source(text, path=target, system="linux"))
    assert configurar_origen.main([], ask=lambda prompt: SECRET) == 0
    out = capsys.readouterr().out
    assert "permisos 600" in out and "flujo RTSP" in out and "clave123" not in out and "192.168" not in out
