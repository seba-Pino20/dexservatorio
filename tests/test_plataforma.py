import importlib
import subprocess
import sys
from pathlib import Path

import pytest

from backend import plataforma, procesos
from config import settings
from scripts import ip_local, supervisor
from scripts import navegador_quiosco as kiosk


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

def test_chromium_is_searched_with_its_usual_names(tmp_path):
    seen = []

    def which(name):
        seen.append(name)
        return "/usr/bin/chromium" if name == "chromium" else None

    assert kiosk.find_chromium(which) == Path("/usr/bin/chromium")
    assert seen[:2] == ["chromium-browser", "chromium"]


def test_missing_chromium_gives_a_clear_error():
    with pytest.raises(kiosk.BrowserNotFound, match="chromium-browser"):
        kiosk.find_chromium(lambda name: None)


def test_windows_uses_edge_and_linux_uses_chromium(tmp_path):
    edge = tmp_path / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    edge.parent.mkdir(parents=True)
    edge.write_text("", encoding="utf-8")
    assert kiosk.find_browser("win32", {"ProgramFiles": str(tmp_path)}) == edge
    assert kiosk.find_browser("linux", which=lambda name: "/usr/bin/" + name) == Path("/usr/bin/chromium-browser")


def test_chromium_command_is_kiosk_with_own_profile_and_without_edge_options(tmp_path):
    browser = Path("/usr/bin/chromium-browser")
    command = kiosk.build_command(browser, tmp_path / "perfil", "http://127.0.0.1:8000/")
    assert command[:3] == [str(browser), "--kiosk", "http://127.0.0.1:8000/"]
    assert f"--user-data-dir={tmp_path / 'perfil'}" in command and "--noerrdialogs" in command
    assert not any(part.startswith("--edge") for part in command)


def test_edge_command_does_not_change(tmp_path):
    command = kiosk.build_command(tmp_path / "msedge.exe", tmp_path / "perfil", "http://127.0.0.1:8000/")
    assert "--edge-kiosk-type=fullscreen" in command and "--disable-infobars" not in command


def test_snap_chromium_keeps_its_profile_inside_snap():
    default = Path("/home/kiosco/.local/share/dexservatorio/navegador")
    assert kiosk.profile_for(Path("/usr/bin/chromium-browser"), default) == default
    assert "snap" in kiosk.profile_for(Path("/snap/bin/chromium"), default).parts


def test_probe_mode_names_chromium(capsys):
    code = kiosk.main(["--probar"], find=lambda: Path("/usr/bin/chromium"), probe=lambda: True, popen=None)
    assert code == 0 and "Chromium encontrado: sí" in capsys.readouterr().out


# --- direcciones de red ---

def test_linux_falls_back_to_hostname_i_when_the_name_gives_only_loopback():
    found = ip_local.local_addresses("linux", by_name=lambda: [], by_command=lambda: ["192.168.1.20"])
    assert found == ["192.168.1.20"]
    assert ip_local.local_addresses("win32", by_name=lambda: [], by_command=lambda: ["x"]) == []


def test_hostname_i_output_is_parsed_and_filtered():
    def run(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="192.168.1.20 127.0.0.1 fe80::1 169.254.3.4 10.0.0.5 \n")

    assert [str(a) for a in ip_local.hostname_addresses(run)] == ["192.168.1.20", "10.0.0.5"]


def test_hostname_i_missing_gives_nothing():
    def run(command, **kwargs):
        raise FileNotFoundError

    assert ip_local.hostname_addresses(run) == []
