import getpass
import os
import subprocess
from pathlib import Path

import pytest

from config import settings
from scripts import limpiar_demo as clean


@pytest.fixture
def profile(tmp_path):
    # un perfil de windows falso con lo que deja la demostracion
    env = {"USERPROFILE": str(tmp_path), "LOCALAPPDATA": str(tmp_path / "local"), "APPDATA": str(tmp_path / "roaming"),
           "TEMP": str(tmp_path / "temp")}
    data = tmp_path / "local" / "Dexservatorio"
    (data / "logs").mkdir(parents=True)
    (data / "logs" / "supervisor.log").write_text("x" * 1000, encoding="utf-8")
    (data / "origen.bin").write_bytes(b"cifrado")
    (data / "respaldos").mkdir()
    (tmp_path / "temp" / "dexservatorio_instalacion_123").mkdir(parents=True)
    (tmp_path / "temp" / "dexservatorio_instalacion_123" / "plan.sh").write_text("x", encoding="utf-8")
    (tmp_path / "temp" / ("torchinductor_" + getpass.getuser())).mkdir()
    (tmp_path / "temp" / "otra_cosa").mkdir()
    (tmp_path / "roaming" / "NVIDIA" / "ComputeCache").mkdir(parents=True)
    (tmp_path / "pip").mkdir()
    return tmp_path, env


def by_action(items, action):
    return [item for item in items if item.action == action]


def test_collect_marks_what_is_deleted_optional_or_only_noticed(profile):
    root, env = profile
    items = clean.collect(environ=env, pip_dir=root / "pip", rules=["python.exe | Inbound | C:\\x\\python.exe"],
                          tasks=["Dexservatorio Servidor"])
    assert {item.path for item in by_action(items, clean.DELETE)} == {
        root / "local" / "Dexservatorio", root / "temp" / "dexservatorio_instalacion_123",
        root / "temp" / ("torchinductor_" + getpass.getuser())}
    assert [item.path for item in by_action(items, clean.OPTIONAL)] == [root / "pip"]
    notices = " ".join(item.title for item in by_action(items, clean.NOTICE))
    assert "CUDA" in notices and "firewall" in notices and "Dexservatorio Servidor" in notices and "navegador" in notices
    assert all(item.path != root / "temp" / "otra_cosa" for item in items)


def test_data_folder_detail_warns_about_the_saved_origin_and_the_backups(profile):
    _, env = profile
    item = clean.data_dir_item(env)
    assert "origen de la camara" in item.detail and "respaldos de la base" in item.detail


@pytest.mark.parametrize("target", ["program", "home", "local", "root", "empty"])
def test_a_custom_data_folder_that_is_not_ours_is_never_deleted(profile, target):
    root, env = profile
    empty = root / "vacia"
    empty.mkdir()
    folder = {"program": settings.BASE_DIR, "home": root, "local": root / "local", "root": Path(root.anchor),
              "empty": empty}[target]
    env = {**env, settings.DATA_DIR_ENV: str(folder)}
    item = clean.data_dir_item(env)
    assert item.action == clean.NOTICE and "no se borra" in item.title


def test_a_custom_data_folder_with_logs_is_deleted(profile):
    root, env = profile
    custom = root / "datos propios"
    (custom / "logs").mkdir(parents=True)
    item = clean.data_dir_item({**env, settings.DATA_DIR_ENV: str(custom)})
    assert item.action == clean.DELETE and item.path == custom


def answers(*texts):
    replies = iter(texts)
    return lambda prompt: next(replies)


def test_nothing_is_deleted_without_writing_si(profile):
    root, env = profile
    items = clean.collect(environ=env, pip_dir=root / "pip")
    lines = []
    assert clean.run(items=items, running=lambda: False, read=answers("s", ""), purge=lambda: 1 / 0,
                     out=lines.append) == 0
    assert (root / "local" / "Dexservatorio").is_dir() and "No se borro nada de la lista." in lines


def test_si_deletes_only_the_marked_folders_and_keeps_pip_by_default(profile):
    root, env = profile
    items = clean.collect(environ=env, pip_dir=root / "pip")
    lines = []
    assert clean.run(items=items, running=lambda: False, read=answers("si", ""), purge=lambda: 1 / 0,
                     out=lines.append) == 0
    # de la carpeta de datos solo quedan los respaldos de la base
    assert [path.name for path in (root / "local" / "Dexservatorio").iterdir()] == ["respaldos"]
    assert not (root / "temp" / "dexservatorio_instalacion_123").exists()
    assert (root / "temp" / "otra_cosa").is_dir() and (root / "pip").is_dir()
    assert (root / "roaming" / "NVIDIA" / "ComputeCache").is_dir()
    assert any(line.startswith("Espacio liberado:") for line in lines)


def test_pip_cache_is_purged_only_with_its_own_si(profile):
    root, env = profile
    called = []
    items = clean.collect(environ=env, pip_dir=root / "pip")
    clean.run(items=items, running=lambda: False, read=answers("", "SI"), purge=lambda: called.append(1) or True,
              out=lambda line: None)
    assert called == [1] and (root / "local" / "Dexservatorio").is_dir()


def test_end_of_input_counts_as_no(profile):
    root, env = profile

    def closed(prompt):
        raise EOFError

    clean.run(items=clean.collect(environ=env), running=lambda: False, read=closed, out=lambda line: None)
    assert (root / "local" / "Dexservatorio").is_dir()


def test_dry_run_and_running_demo_delete_nothing(profile):
    root, env = profile
    items = clean.collect(environ=env)
    assert clean.run(dry_run=True, items=items, running=lambda: False, read=answers("SI"), out=lambda line: None) == 0
    lines = []
    assert clean.run(items=items, running=lambda: True, read=answers("SI"), out=lines.append) == 1
    assert "detener_demo.bat" in lines[0] and (root / "local" / "Dexservatorio").is_dir()


def test_folders_with_junctions_inside_are_left_alone(profile, tmp_path_factory):
    root, env = profile
    outside = tmp_path_factory.mktemp("fuera")
    (outside / "importante.txt").write_text("no tocar", encoding="utf-8")
    link = root / "local" / "Dexservatorio" / "enlace"
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip("no se pudo crear el junction")
    lines = []
    clean.delete(clean.collect(environ=env), out=lines.append)
    assert (outside / "importante.txt").read_text(encoding="utf-8") == "no tocar"
    assert (root / "local" / "Dexservatorio").is_dir() and any("junctions" in line for line in lines)
    os.rmdir(link)


def test_firewall_query_filters_by_program_and_keeps_the_lines(monkeypatch):
    seen = []
    lines = clean.firewall_rules([r"C:\Py\python.exe", r"C:\Ana's\python.exe"],
                                 lines=lambda command: seen.append(command) or ["python.exe | Inbound | C:\\Py\\python.exe"])
    assert lines == ["python.exe | Inbound | C:\\Py\\python.exe"]
    assert "-Program $p" in seen[0] and "'C:\\Ana''s\\python.exe'" in seen[0]


def test_python_programs_include_the_venv_and_its_base_python():
    programs = clean.python_programs()
    assert str(settings.BASE_DIR / ".venv" / "Scripts" / "python.exe") in programs
    assert any(name.endswith("pythonw.exe") for name in programs)


def test_bat_dry_run_with_a_fake_profile_lists_and_deletes_nothing(profile):
    from scripts.revisar_arranque import port_open

    # con una demostracion abierta el limpiador se niega a seguir, igual que en la prueba de abajo
    if port_open(settings.HOST, settings.PORT):
        pytest.skip("hay una demostracion corriendo")
    root, env = profile
    # el USERPROFILE real, con uno falso powershell deja su cache de modulos en la carpeta del programa
    full = {**os.environ, **env, "USERPROFILE": os.environ["USERPROFILE"], "DEXSERVATORIO_SIN_NAVEGADOR": "1",
            "PIP_CACHE_DIR": str(root / "pip")}
    full.pop("NoDefaultCurrentDirectoryInExePath", None)
    full.pop(settings.DATA_DIR_ENV, None)
    result = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "limpiar_demo.bat"), "/probar"], cwd=settings.BASE_DIR,
                            env=full, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    assert str(root / "local" / "Dexservatorio") in result.stdout and "Modo prueba: no se borra nada." in result.stdout
    assert (root / "local" / "Dexservatorio").is_dir()


def test_bat_with_si_deletes_the_fake_profile_folders_only(profile):
    from scripts.revisar_arranque import port_open

    if port_open(settings.HOST, settings.PORT):
        pytest.skip("hay una demostracion corriendo")
    root, env = profile
    # el USERPROFILE real, con uno falso powershell deja su cache de modulos en la carpeta del programa
    full = {**os.environ, **env, "USERPROFILE": os.environ["USERPROFILE"], "DEXSERVATORIO_SIN_NAVEGADOR": "1",
            "PIP_CACHE_DIR": str(root / "pip")}
    full.pop("NoDefaultCurrentDirectoryInExePath", None)
    full.pop(settings.DATA_DIR_ENV, None)
    result = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "limpiar_demo.bat")], cwd=settings.BASE_DIR, env=full,
                            input="SI\n\n", capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    assert [path.name for path in (root / "local" / "Dexservatorio").iterdir()] == ["respaldos"]
    assert (root / "pip").is_dir()
    assert (root / "temp" / "otra_cosa").is_dir()


def test_bat_leaves_nothing_in_the_program_folder(profile):
    # nada nuevo en la carpeta del programa despues de correr el limpiador, por ejemplo cachés de powershell
    root, env = profile
    before = {path.name for path in settings.BASE_DIR.iterdir()}
    full = {**os.environ, **env, "USERPROFILE": os.environ["USERPROFILE"], "DEXSERVATORIO_SIN_NAVEGADOR": "1",
            "PIP_CACHE_DIR": str(root / "pip")}
    full.pop("NoDefaultCurrentDirectoryInExePath", None)
    subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "limpiar_demo.bat"), "/probar"], cwd=settings.BASE_DIR, env=full,
                   capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    assert {path.name for path in settings.BASE_DIR.iterdir()} == before
