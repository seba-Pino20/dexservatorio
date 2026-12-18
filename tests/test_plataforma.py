import importlib
import subprocess
import sys
from pathlib import Path

import pytest

from backend import plataforma, procesos
from config import settings
from scripts import supervisor


# --- deteccion de la plataforma ---

def test_windows_and_linux_are_told_apart():
    assert plataforma.is_windows("win32") and not plataforma.is_linux("win32")
    assert plataforma.is_linux("linux") and not plataforma.is_windows("linux")


def test_jetson_is_detected_by_the_tegra_release_file(tmp_path):
    release = tmp_path / "nv_tegra_release"
    release.write_text("# R36 (release), REVISION: 4.0", encoding="utf-8")
    assert plataforma.is_jetson("linux", release=release, model=tmp_path / "no")


def test_jetson_is_detected_by_the_board_name(tmp_path):
    model = tmp_path / "model"
    model.write_bytes(b"NVIDIA Jetson Orin Nano Developer Kit\x00")
    assert plataforma.is_jetson("linux", release=tmp_path / "no", model=model)


def test_a_plain_linux_pc_or_windows_is_not_a_jetson(tmp_path):
    model = tmp_path / "model"
    model.write_text("Raspberry Pi 5", encoding="utf-8")
    assert not plataforma.is_jetson("linux", release=tmp_path / "no", model=model)
    assert not plataforma.is_jetson("linux", release=tmp_path / "no", model=tmp_path / "tampoco")
    assert not plataforma.is_jetson("win32", release=model, model=model)


def test_description_for_the_log():
    assert plataforma.describe("win32", "AMD64") == "windows amd64"
    assert plataforma.describe("darwin", "arm64") == "darwin arm64"


def test_this_windows_pc_is_described_as_windows():
    assert plataforma.describe().startswith("windows")


# --- carpeta de datos del usuario ---

def test_data_dir_on_windows_does_not_change():
    assert settings.resolve_user_data_dir({"LOCALAPPDATA": r"C:\datos"}, system="win32") == Path(r"C:\datos") / "Dexservatorio"
    assert settings.resolve_user_data_dir({}) == settings.resolve_user_data_dir({}, system="win32")


def test_data_dir_on_linux_follows_xdg(tmp_path):
    assert settings.resolve_user_data_dir({"XDG_DATA_HOME": str(tmp_path)}, system="linux") == tmp_path / "dexservatorio"


def test_data_dir_on_linux_defaults_to_local_share_in_home(tmp_path):
    expected = tmp_path / ".local" / "share" / "dexservatorio"
    assert settings.resolve_user_data_dir({"HOME": str(tmp_path)}, system="linux") == expected
    # una xdg relativa no vale segun la especificacion y se ignora
    assert settings.resolve_user_data_dir({"HOME": str(tmp_path), "XDG_DATA_HOME": "rel"}, system="linux") == expected


def test_data_dir_variable_wins_on_linux_too(tmp_path):
    environ = {"HOME": str(tmp_path), settings.DATA_DIR_ENV: str(tmp_path / "datos")}
    assert settings.resolve_user_data_dir(environ, system="linux") == tmp_path / "datos"


# --- procesos y supervisor ---

def test_on_linux_the_server_is_tied_to_the_supervisor_and_on_windows_not():
    assert procesos.child_options("linux") == {"preexec_fn": procesos.die_with_parent}
    assert procesos.child_options("win32") == {}


def test_procesos_imports_without_windows_types(monkeypatch):
    import ctypes

    monkeypatch.setitem(sys.modules, "ctypes.wintypes", None)
    monkeypatch.delattr(ctypes, "wintypes", raising=False)
    reloaded = importlib.reload(procesos)
    try:
        assert reloaded.wintypes is None
        assert reloaded.child_options("linux")
    finally:
        monkeypatch.undo()
        importlib.reload(procesos)


def test_supervisor_passes_the_extra_options_to_the_server_process():
    calls = []

    class Process:
        pid = 1
        stdout = iter(())

        def poll(self):
            return 0

    def popen(command, **kwargs):
        calls.append(kwargs)
        return Process()

    sup = supervisor.Supervisor(["python"], dict, popen=popen, kill=lambda pid: None, sleep=lambda s: sup.stop(),
                                extra_options={"preexec_fn": "x"})
    sup.run()
    assert calls[0]["preexec_fn"] == "x" and "creationflags" not in calls[0]


# --- navegador ---


# --- direcciones de red ---
