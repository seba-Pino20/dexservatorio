import logging
import subprocess
import threading

import pytest

from config import settings
from scripts import navegador_quiosco as kiosk
from scripts.navegador_quiosco import BrowserNotFound, KioskLauncher, build_command, find_edge


# --- ubicación de Edge ---

def make_edge(base):
    path = base / kiosk.EDGE_RELATIVE_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")
    return path


def test_edge_is_found_with_the_program_files_variables(tmp_path):
    expected = make_edge(tmp_path / "x86")
    assert find_edge({"ProgramFiles(x86)": str(tmp_path / "x86")}) == expected


def test_x86_folder_is_tried_first_and_then_program_files(tmp_path):
    first = make_edge(tmp_path / "x86")
    second = make_edge(tmp_path / "pf")
    environ = {"ProgramFiles(x86)": str(tmp_path / "x86"), "ProgramFiles": str(tmp_path / "pf")}
    assert find_edge(environ) == first
    assert find_edge({"ProgramFiles": environ["ProgramFiles"]}) == second


def test_missing_edge_gives_a_clear_error(tmp_path):
    with pytest.raises(BrowserNotFound, match="Edge"):
        find_edge({"ProgramFiles": str(tmp_path)})
    with pytest.raises(BrowserNotFound):
        find_edge({})


# --- comando ---

def test_command_opens_the_local_page_in_fullscreen_kiosk_with_its_own_profile(tmp_path):
    command = build_command(tmp_path / "msedge.exe", tmp_path / "perfil", kiosk_url := kiosk.kiosk_url())
    assert command[0] == str(tmp_path / "msedge.exe")
    assert command[command.index("--kiosk") + 1] == kiosk_url
    assert "--edge-kiosk-type=fullscreen" in command
    assert f"--user-data-dir={tmp_path / 'perfil'}" in command
    assert all(isinstance(part, str) for part in command)


def test_url_is_the_local_address_without_credentials():
    url = kiosk.kiosk_url()
    assert url == f"http://{settings.HOST}:{settings.PORT}/"
    assert "@" not in url and settings.HOST == "127.0.0.1"


def test_profile_is_outside_the_repository():
    assert settings.BASE_DIR not in settings.KIOSK_PROFILE_DIR.parents
    assert settings.KIOSK_PROFILE_DIR.name == "navegador"


# --- lanzador con procesos simulados ---

class FakeProc:
    def __init__(self, rig, lives):
        self.pid = 2000 + len(rig.launches)
        self.started = rig.now
        self.lives = lives
        self._rig = rig

    def poll(self):
        if self.lives is not None and self._rig.now - self.started >= self.lives:
            return 0
        return None


class Rig:
    def __init__(self, limit=1000, lives=(), probes=()):
        self.now = 0.0
        self.limit = limit
        self.stop = threading.Event()
        self.lives = list(lives)
        self.probes = list(probes)
        self.launches = []
        self.kills = []
        self.popen_kwargs = []
        self.probe_calls = 0

    def sleep(self, seconds):
        self.now += seconds
        if self.now >= self.limit:
            self.stop.set()

    def popen(self, command, **kwargs):
        lives = self.lives[len(self.launches)] if len(self.launches) < len(self.lives) else None
        proc = FakeProc(self, lives)
        self.launches.append(proc)
        self.popen_kwargs.append((command, kwargs))
        return proc

    def probe(self):
        self.probe_calls += 1
        return self.probes.pop(0) if self.probes else True

    def kill(self, pid):
        self.kills.append((pid, self.now))

    def launcher(self):
        return KioskLauncher(["edge", "--kiosk"], probe=self.probe, popen=self.popen, kill=self.kill,
                             sleep=self.sleep, stop_event=self.stop)

    def starts(self):
        return [proc.started for proc in self.launches]


def test_browser_is_not_opened_until_the_server_responds():
    rig = Rig(limit=30, probes=[False, False, False, True])
    rig.launcher().run()
    assert rig.starts() == [3 * settings.KIOSK_POLL_SECONDS]


def test_browser_is_opened_with_the_command_and_without_capturing_output():
    rig = Rig(limit=5)
    rig.launcher().run()
    command, kwargs = rig.popen_kwargs[0]
    assert command == ["edge", "--kiosk"]
    assert kwargs == {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


def test_browser_is_opened_again_5_seconds_after_it_closes():
    rig = Rig(limit=40, lives=[10, 10, None])
    rig.launcher().run()
    assert rig.starts() == [0, 15, 30]
    assert settings.KIOSK_RELAUNCH_SECONDS == 5


def test_it_waits_for_the_server_again_before_reopening():
    rig = Rig(limit=60, lives=[10, None], probes=[True, False, False, True])
    rig.launcher().run()
    assert rig.starts() == [0, 15 + 2 * settings.KIOSK_POLL_SECONDS]


def test_stopping_while_waiting_for_the_server_never_opens_the_browser():
    rig = Rig(limit=6, probes=[False] * 50)
    rig.launcher().run()
    assert rig.launches == []


def test_stopping_closes_the_browser_and_does_not_reopen_it():
    rig = Rig(limit=20)
    rig.launcher().run()
    assert len(rig.launches) == 1
    assert [pid for pid, _ in rig.kills] == [2000]


def test_keyboard_interrupt_closes_the_browser():
    rig = Rig()
    launcher = rig.launcher()

    def interrupt(seconds):
        raise KeyboardInterrupt

    launcher._sleep = interrupt
    with pytest.raises(KeyboardInterrupt):
        launcher.run()
    assert [pid for pid, _ in rig.kills] == [2000]


def test_logs_do_not_include_addresses(caplog):
    rig = Rig(limit=30, lives=[10, None], probes=[False, True])
    with caplog.at_level(logging.INFO):
        rig.launcher().run()
    assert "Navegador iniciado" in caplog.text and "se cerró" in caplog.text
    assert "://" not in caplog.text and str(settings.PORT) not in caplog.text


# --- script ---

def test_probe_mode_shows_the_arguments_without_opening_anything(capsys, tmp_path):
    def fail(*args, **kwargs):
        raise AssertionError("no debe abrir nada")

    code = kiosk.main(["--probar"], find=lambda: tmp_path / "msedge.exe", probe=lambda: False, popen=fail)
    out = capsys.readouterr().out
    assert code == 0
    assert "Edge encontrado: sí" in out and "Servidor responde: no" in out
    assert "--kiosk" in out and "--edge-kiosk-type=fullscreen" in out
    assert "<carpeta de datos del usuario>" in out
    assert str(settings.USER_DATA_DIR) not in out


def test_main_reports_a_missing_browser_and_returns_1(capsys):
    def missing():
        raise BrowserNotFound("No se encontró Microsoft Edge")

    assert kiosk.main([], find=missing) == 1
    assert "No se encontró Microsoft Edge" in capsys.readouterr().err
