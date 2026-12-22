import os
import re
import subprocess
from pathlib import Path

import pytest

from config import settings
from scripts import ip_local

SCRIPTS = settings.BASE_DIR / "scripts"
ROOT_BATS = {"iniciar_demo.bat", "iniciar_red.bat", "instalar_requisitos.bat", "instalar_requisitos_cpu.bat", "detener_demo.bat",
             "limpiar_demo.bat"}


def bat_path(name):
    # Los 4 .bat de uso diario están en la raíz del proyecto, el resto en scripts
    return (settings.BASE_DIR if name in ROOT_BATS else SCRIPTS) / name
NAMES = ["iniciar_demo.bat", "iniciar_red.bat", "instalar_requisitos.bat", "instalar_requisitos_cpu.bat", "detener_demo.bat",
         "empaquetar.bat", "limpiar_demo.bat"]


def read(name):
    return bat_path(name).read_bytes().decode("ascii")


@pytest.mark.parametrize("name", NAMES)
def test_script_is_ascii_with_crlf_line_endings(name):
    # cmd falla con las etiquetas si hay saltos de línea sueltos, y con tildes según la página de códigos
    data = bat_path(name).read_bytes()
    data.decode("ascii")
    assert data.count(b"\n") > 0 and data.count(b"\n") == data.count(b"\r\n")


@pytest.mark.parametrize("name", NAMES)
def test_scripts_do_not_touch_tasks_or_automatic_logon(name):
    text = read(name).lower()
    for word in ("schtasks", "register-scheduledtask", "autoadminlogon", "winlogon", "netplwiz", "netsh", "firewall-rule"):
        assert word not in text


@pytest.mark.parametrize("name", ["iniciar_demo.bat", "iniciar_red.bat", "instalar_requisitos.bat", "empaquetar.bat"])
def test_scripts_never_ask_for_data_and_every_pause_can_be_skipped(name):
    text = read(name).lower()
    assert "set /p" not in text
    pauses = [line for line in text.splitlines() if "pause" in line and not line.lstrip().startswith("rem")]
    assert pauses and all("if not defined dexservatorio_sin_navegador" in line for line in pauses)


# --- iniciar_demo.bat ---

def test_demo_runs_the_supervisor_without_window_and_opens_the_normal_browser():
    text = read("iniciar_demo.bat")
    assert 'start "" ".venv\\Scripts\\pythonw.exe" -m scripts.supervisor' in text
    assert 'start "" "http://127.0.0.1:%APP_PORT%/"' in text
    assert "--kiosk" not in text and "navegador_quiosco" not in text and "msedge" not in text.lower()


def test_demo_reads_the_port_from_settings_and_has_no_other_addresses():
    text = read("iniciar_demo.bat")
    assert "settings.PORT" in text
    assert not re.search(r"APP_PORT=\d", text)
    for url in re.findall(r"(?:https?|rtsp)://\S+", text):
        assert url.startswith("http://127.0.0.1:%APP_PORT%")


def test_demo_checks_the_database_from_settings_not_from_a_fixed_path():
    text = read("iniciar_demo.bat")
    assert "settings.DB_PATH" in text and "dexservatorio.db" not in text


def test_demo_always_uses_the_test_video_and_ignores_the_saved_origin():
    text = read("iniciar_demo.bat")
    # el video lo elige config/settings.py segun DEXSERVATORIO_DEMO_ESCENA, sin la variable es demo_aves_desfile.mp4
    assert "-m scripts.video_demo" in text
    assert 'set "DEXSERVATORIO_VIDEO_SOURCE=%DEMO_VIDEO%"' in text
    assert text.index("scripts.video_demo") < text.index("DEXSERVATORIO_VIDEO_SOURCE=")
    assert f'set "{settings.IGNORE_STORED_SOURCE_ENV}=1"' in text
    # No lee el origen guardado ni elige otro video
    assert "configurar_origen" not in text and "*.mp4" not in text
    assert "if defined DEXSERVATORIO_VIDEO_SOURCE" not in text
    # Las variables se fijan antes de arrancar el supervisor
    assert text.index(settings.IGNORE_STORED_SOURCE_ENV) < text.index("scripts.supervisor")
    assert text.index("DEXSERVATORIO_VIDEO_SOURCE=") < text.index("scripts.supervisor")


def test_demo_checks_the_port_and_explains_and_cleans_up_when_the_server_does_not_start():
    text = read("iniciar_demo.bat")
    port = text.index("-m scripts.revisar_arranque puerto")
    assert port < text.index("scripts.supervisor")
    assert "if errorlevel 3 goto :open" in text[port:port + 120]
    # solo cuenta como listo si /api/salud responde bien, no cualquier pagina en el puerto
    assert "curl.exe -s -f" in text
    timeout = text.index("El servidor no respondio a tiempo.")
    rest = text[timeout:]
    assert rest.index("-m scripts.revisar_arranque causa") < rest.index('call "%~dp0detener_demo.bat"') < rest.index("goto :fail")


def test_demo_messages_say_what_to_do():
    text = read("iniciar_demo.bat")
    assert text.count("Copie de nuevo la carpeta completa del paquete.") == 3
    assert "El .venv no funciona en este PC. Cambiele el nombre o borrelo y ejecute instalar_requisitos.bat" in text
    assert "Ejecute instalar_requisitos.bat, que la crea." in text


def test_demo_does_not_enable_the_network_mode():
    assert settings.NETWORK_ENV not in read("iniciar_demo.bat")


# --- iniciar_red.bat ---

def test_network_script_enables_the_network_mode_and_reuses_the_demo():
    text = read("iniciar_red.bat")
    assert f'set "{settings.NETWORK_ENV}=1"' in text
    assert 'call "%~dp0iniciar_demo.bat"' in text
    assert text.index(f'set "{settings.NETWORK_ENV}=1"') < text.index('call "%~dp0iniciar_demo.bat"')


def test_network_script_warns_about_exposure_and_the_firewall_before_starting():
    text = read("iniciar_red.bat").lower()
    start = text.index('call "%~dp0iniciar_demo.bat"')
    warning = text[:start]
    assert "sin contrasena" in warning and "firewall" in warning and "red local" in warning


def test_network_script_shows_the_address_with_the_port_from_settings():
    text = read("iniciar_red.bat")
    assert "scripts.ip_local" in text and "settings.PORT" in text
    assert "http://%%A:%APP_PORT%" in text
    assert not re.search(r"APP_PORT=\d", text)


def test_network_script_only_prints_addresses_that_answer():
    text = read("iniciar_red.bat")
    assert text.index("curl.exe") < text.index("Abra esto en el telefono")


# --- instalar_requisitos.bat y su atajo instalar_requisitos_cpu.bat ---

def test_installer_uses_only_the_runtime_requirements_and_decides_in_python():
    text = read("instalar_requisitos.bat")
    assert "requirements.txt" in text and "requirements-dev" not in text and "npm" not in text.lower()
    assert "-m scripts.preparar_instalacion" in text and "--revisar-gpu" in text
    assert "--no-deps" in text and "--index-url %DEX_INDICE%" in text
    # las urls y versiones salen de requirements.txt y del modulo, no del .bat
    assert "download.pytorch.org" not in text and "cu126" not in text


def test_installer_does_not_hardcode_the_torch_versions():
    text = read("instalar_requisitos.bat") + read("instalar_requisitos_cpu.bat")
    assert not re.search(r"torch(vision)?==\d", text)


def test_cpu_shortcut_calls_the_installer_with_cpu_and_passes_everything_else():
    text = read("instalar_requisitos_cpu.bat")
    assert 'call "%~dp0instalar_requisitos.bat" /cpu %*' in text
    assert "exit /b %errorlevel%" in text and "pip" not in text


def run_installer(*args, path=None, name="instalar_requisitos.bat", root=None, extra_env=None):
    env = {**os.environ, "DEXSERVATORIO_SIN_NAVEGADOR": "1"}
    env.pop("NoDefaultCurrentDirectoryInExePath", None)
    if path is not None:
        env["PATH"] = path
    env.update(extra_env or {})
    script = (root / name) if root else bat_path(name)
    # Una sola línea con cada argumento entre comillas: la ruta del proyecto y la de python.exe pueden tener espacios
    command = " ".join(f'"{part}"' for part in (script, *args))
    return subprocess.run(command, shell=True, cwd=root or settings.BASE_DIR, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=180)


def fake_nvidia_smi(folder, header):
    # un nvidia-smi falso que va primero en el path, sin argumentos muestra la cabecera y con argumentos el nombre
    folder.mkdir()
    (folder / "nvidia-smi.cmd").write_bytes(
        ('@echo off\r\nif "%~1"=="" (echo ^| ' + header + ' ^|) else (echo GPU de prueba)\r\n').encode("ascii"))
    return str(folder) + os.pathsep + os.environ["PATH"]


def test_cpu_dry_run_lists_the_packages_without_the_cuda_tag_and_changes_nothing():
    before = (SCRIPTS.parent / ".venv").exists()
    result = run_installer("/probar", name="instalar_requisitos_cpu.bat")
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert "Modo prueba" in out and "download.pytorch.org/whl/cpu" in out and "Se instala PyTorch para CPU, como se pidio." in out
    pins = dict(line.split("==") for line in out.splitlines() if re.fullmatch(r"torch(vision)?==[\d.]+\+cpu", line.strip()))
    assert set(pins) == {"torch", "torchvision"}
    assert "+cu" not in out and "--extra-index-url" not in out
    assert "fastapi==" in out and "ultralytics==" in out
    assert "pytest" not in out.lower() and "httpx" not in out.lower()
    assert (SCRIPTS.parent / ".venv").exists() == before


def test_installer_picks_cpu_and_says_why_when_the_driver_is_too_old(tmp_path):
    path = fake_nvidia_smi(tmp_path / "falso", "NVIDIA-SMI 452.00   Driver Version: 452.00   CUDA Version: 11.8")
    result = run_installer("/probar", path=path)
    assert result.returncode == 0, result.stdout
    assert "admite CUDA 11.8 y la GPU necesita 12.6 o mas: se instala PyTorch para CPU" in result.stdout
    assert "actualice el controlador" in result.stdout and "download.pytorch.org/whl/cpu" in result.stdout


def test_installer_picks_the_gpu_with_a_new_driver(tmp_path):
    path = fake_nvidia_smi(tmp_path / "falso", "NVIDIA-SMI 616.92   KMD Version: 616.92   CUDA UMD Version: 13.4")
    result = run_installer("/probar", path=path)
    assert result.returncode == 0, result.stdout
    assert "GPU GPU de prueba con CUDA 13.4: se instala PyTorch para GPU (CUDA 12.6)" in result.stdout
    assert "download.pytorch.org/whl/cu126" in result.stdout and "+cu126" in result.stdout


def test_installer_with_gpu_stops_when_the_gpu_does_not_serve(tmp_path):
    path = fake_nvidia_smi(tmp_path / "falso", "NVIDIA-SMI 452.00   Driver Version: 452.00   CUDA Version: 11.8")
    result = run_installer("/gpu", "/probar", path=path)
    assert result.returncode == 1
    assert "Se pidio /gpu pero el controlador NVIDIA admite CUDA 11.8" in result.stdout


def test_installer_rejects_cpu_and_gpu_together_and_more_than_one_path():
    for args in (("/cpu", "/gpu"), ("uno", "dos")):
        result = run_installer(*args)
        assert result.returncode == 1 and "Uso:" in result.stdout


@pytest.fixture
def installer_copy(tmp_path):
    # copia minima del instalador para probar los casos que se detienen antes de crear o descargar algo
    root = tmp_path / "paquete con espacios y ñandú"
    (root / "scripts").mkdir(parents=True)
    for name in ("instalar_requisitos.bat", "instalar_requisitos_cpu.bat", "requirements.txt"):
        (root / name).write_bytes((settings.BASE_DIR / name).read_bytes())
    for name in ("revisar_python.py", "preparar_instalacion.py"):
        (root / "scripts" / name).write_bytes((SCRIPTS / name).read_bytes())
    return root


def test_installer_without_internet_stops_before_creating_anything(installer_copy):
    import sys
    offline = {"HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": ""}
    result = run_installer(sys.executable, "/cpu", root=installer_copy, extra_env=offline)
    assert result.returncode == 1, result.stdout
    assert "Sin conexion a internet: la instalacion lo necesita una sola vez (unos 300 MB)" in result.stdout
    assert not (installer_copy / ".venv").exists()


def test_installer_stops_on_a_venv_from_another_pc(installer_copy):
    import sys
    broken = installer_copy / ".venv" / "Scripts" / "python.exe"
    broken.parent.mkdir(parents=True)
    broken.write_bytes(b"no es un programa")
    result = run_installer(sys.executable, "/cpu", root=installer_copy)
    assert result.returncode == 1, result.stdout
    assert "El .venv que ya existe no funciona en este PC" in result.stdout and "borrelo" in result.stdout
    assert broken.read_bytes() == b"no es un programa"


def test_installer_accepts_the_path_of_a_python_exe_in_any_order():
    import sys
    for args in ((sys.executable, "/probar"), ("/probar", sys.executable)):
        result = run_installer(*args)
        assert result.returncode == 0, result.stdout
        assert "Python 3." in result.stdout and "Modo prueba" in result.stdout


def test_installer_says_clearly_when_the_given_python_does_not_exist():
    result = run_installer(r"Z:\no_existe\python.exe", "/probar")
    assert result.returncode == 1 and "No existe el archivo" in result.stdout


def test_installer_lists_the_options_when_there_is_no_python_3_12():
    result = run_installer("/probar", path=r"C:\Windows\System32")
    assert result.returncode == 1
    for text in ("py -3.12", "python.org", "instalar_requisitos.bat \"D:\\Python312\\python.exe\"", "3.11 a 3.14"):
        assert text in result.stdout


def test_installer_warns_when_the_python_is_not_3_12():
    text = read("instalar_requisitos.bat")
    # el rango lo decide scripts.revisar_python, el instalador solo avisa si no es 3.12
    assert "-m scripts.revisar_python" in text and "if errorlevel 2 goto :fail" in text and "no esta probado" in text


def test_installer_removes_every_file_that_the_plan_writes(tmp_path):
    # si preparar_instalacion escribe un archivo que el .bat no borra, rd no puede quitar la carpeta temporal
    from scripts import preparar_instalacion as prep

    prep.prepare(tmp_path / "plan", forced="cpu", internet=lambda urls: True, venv_check=lambda: None, out=lambda line: None)
    written = {path.name for path in (tmp_path / "plan").iterdir()}
    # la etiqueta, no los call :cleanup de mas arriba
    cleanup = read("instalar_requisitos.bat").split("\r\n:cleanup\r\n", 1)[1].split("exit /b", 1)[0]
    deleted = set(re.findall(r'"%PLAN_DIR%\\([^"]+)"', cleanup))
    assert written and written <= deleted, written - deleted


def test_installer_cleanup_really_removes_the_plan_folder(tmp_path):
    # se ejecuta el bloque :cleanup del .bat sobre una carpeta con lo que deja preparar_instalacion
    from scripts import preparar_instalacion as prep

    plan = tmp_path / "plan con espacios"
    prep.prepare(plan, forced="cpu", internet=lambda urls: True, venv_check=lambda: None, out=lambda line: None)
    block = read("instalar_requisitos.bat").split("\r\n:cleanup\r\n", 1)[1].split("exit /b", 1)[0]
    script = tmp_path / "limpiar.cmd"
    script.write_bytes(("@echo off\r\nset \"PLAN_DIR=%s\"\r\n" % plan + block + "exit /b 0\r\n").encode("ascii"))
    result = subprocess.run(["cmd", "/c", str(script)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and not plan.exists(), result.stdout + result.stderr


@pytest.mark.parametrize("forced", ["/cpu", "/gpu"])
def test_installer_leaves_no_temporary_folder_when_it_stops(installer_copy, tmp_path, forced):
    import sys
    temp = tmp_path / "temp"
    temp.mkdir()
    offline = {"HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "", "TEMP": str(temp)}
    result = run_installer(sys.executable, forced, root=installer_copy, extra_env=offline)
    assert result.returncode == 1
    assert list(temp.iterdir()) == []


def test_installer_only_removes_the_temporary_folder_it_created():
    text = read("instalar_requisitos.bat").lower()
    code = [line.strip() for line in text.splitlines() if not line.lstrip().startswith("rem")]
    removals = [line for line in code if re.match(r"(del|rd|rmdir)\b", line)]
    assert removals and all("%plan_dir%" in line for line in removals)
    assert "/s" not in " ".join(removals)


# --- empaquetar.bat ---

def test_packaging_never_deletes_and_stops_if_the_destination_exists():
    text = read("empaquetar.bat").lower()
    code = "\n".join(line for line in text.splitlines() if not line.startswith("rem"))
    assert not re.search(r"^\s*(del|rmdir|rd|erase|move)\b", code, re.MULTILINE)
    for word in ("remove-item", "/mir", "/purge"):
        assert word not in code
    assert 'if exist "%dest%"' in code


def test_packaging_does_not_take_node_git_tests_or_backups():
    text = read("empaquetar.bat")
    code = "\n".join(line for line in text.splitlines() if not line.lower().startswith("rem"))
    for name in ("node_modules", ".git", "tests", "requirements-dev", "pytest.ini", "respaldos", "frontend\\src"):
        assert name not in code
    assert 'robocopy "frontend\\dist"' in code and "demo_aves_desfile.mp4" in code and "demo_aves_v2.mp4" in code and "CREDITOS.md" in code and "cisne.mp4" not in code and "modelo_aves_humedal.pt" in code


def test_packaging_creates_the_database_from_the_seed_and_checks_it():
    text = read("empaquetar.bat")
    assert "scripts.cargar_semilla" in text and "(e, a) == (6, 0)" in text
    assert "data\\dexservatorio.db\" \"%DEST%" not in text  # nunca copia la base de trabajo


@pytest.fixture
def package(tmp_path):
    needed = [settings.MODEL_PATH, settings.BASE_DIR / "data" / "videos" / "demo_aves_v2.mp4",
              settings.BASE_DIR / "data" / "videos" / "demo_aves_desfile.mp4",
              settings.BASE_DIR / "data" / "videos" / "CREDITOS.md", settings.FRONTEND_DIST_DIR / "index.html"]
    if not all(path.is_file() for path in needed):
        pytest.skip("faltan el modelo, el video de prueba o la interfaz compilada")
    destination = tmp_path / "paquete"
    env = {key: value for key, value in os.environ.items() if key != settings.DB_PATH_ENV}
    env["DEXSERVATORIO_SIN_NAVEGADOR"] = "1"
    result = subprocess.run(["cmd", "/c", str(bat_path("empaquetar.bat")), str(destination)], cwd=settings.BASE_DIR,
                            env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    return destination, result


def test_the_package_has_what_is_needed_and_nothing_else(package):
    destination, result = package
    assert result.returncode == 0, result.stdout + result.stderr
    for relative in ("frontend/dist/index.html", "frontend/dist/admin.html", "models/modelo_aves_humedal.pt", "data/videos/demo_aves_v2.mp4", "data/videos/demo_aves_desfile.mp4", "data/videos/CREDITOS.md",
                     "data/dexservatorio.db", "data/semilla_especies.json", "data/clases_modelo.json",
                     "requirements.txt", "README.md", "LEEME.txt", "iniciar_demo.bat",
                     "iniciar_red.bat", "instalar_requisitos.bat", "instalar_requisitos_cpu.bat", "detener_demo.bat",
                     "limpiar_demo.bat", "scripts/limpiar_demo.py", "scripts/preparar_instalacion.py", "backend/api/app.py", "config/settings.py", "docs/instalacion.md"):
        assert (destination / relative).is_file(), relative
    for relative in (".git", "tests", ".venv", "frontend/node_modules", "frontend/src", "requirements-dev.txt",
                     "pytest.ini", "data/dataset", "scripts/instalar_tarea.ps1", "scripts/quitar_tarea.ps1", "scripts/empaquetar.bat",
                     "scripts/iniciar_demo.bat", "data/videos/cisne.mp4"):
        assert not (destination / relative).exists(), relative
    assert not list(destination.rglob("__pycache__"))


def readme_package_line(destination, label):
    # la linea de la seccion de archivos de cada paquete que empieza con label, por ejemplo Paquete de Windows
    import re
    text = (destination / "README.md").read_text(encoding="utf-8")
    assert "## Archivos de cada paquete" in text and "empaquetar.bat" not in text
    line = next(line for line in text.splitlines() if line.startswith("- " + label))
    return re.findall(r"`([^`]+\.(?:bat|sh))`", line)


def test_the_package_readme_lists_the_windows_files_that_really_come(package):
    destination, result = package
    assert result.returncode == 0
    names = readme_package_line(destination, "Paquete de Windows")
    assert names and all(name.endswith(".bat") and (destination / name).is_file() for name in names), names
    assert sorted(path.name for path in destination.glob("*.bat")) == sorted(names)


def test_the_package_database_is_clean(package):
    import sqlite3
    destination, _ = package
    # con wal, la base del paquete no debe llevar archivos -wal ni -shm sobrantes
    assert sorted(path.name for path in (destination / "data").glob("dexservatorio.db*")) == ["dexservatorio.db"]
    conn = sqlite3.connect(destination / "data" / "dexservatorio.db")
    try:
        assert conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0] == 6
        assert conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0] == 0
    finally:
        conn.close()


def test_packaging_refuses_an_existing_destination_and_leaves_it_alone(tmp_path):
    destination = tmp_path / "ya_existe"
    destination.mkdir()
    (destination / "mio.txt").write_text("no tocar", encoding="utf-8")
    env = {**os.environ, "DEXSERVATORIO_SIN_NAVEGADOR": "1"}
    result = subprocess.run(["cmd", "/c", str(bat_path("empaquetar.bat")), str(destination)], cwd=settings.BASE_DIR,
                            env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    assert result.returncode == 1 and "ya existe" in result.stdout
    assert [path.name for path in destination.iterdir()] == ["mio.txt"]


# --- detener_demo.bat ---

def test_stop_ends_the_whole_process_tree_and_checks_the_port():
    text = read("detener_demo.bat")
    assert "taskkill.exe" in text and "/T" in text and "/F" in text
    assert "scripts\\.(supervisor|iniciar_servidor)" in text
    assert "Get-NetTCPConnection" in text and "settings.PORT" in text


# --- scripts.ip_local ---

def addresses_from(*texts):
    return lambda host, port, family: [(family, 1, 6, "", (text, 0)) for text in texts]


def test_ip_local_drops_loopback_link_local_and_unspecified():
    found = ip_local.candidate_addresses(hostname=lambda: "pc", resolve=addresses_from(
        "127.0.0.1", "169.254.10.5", "0.0.0.0", "192.168.1.20"))
    assert [str(address) for address in found] == ["192.168.1.20"]


def test_ip_local_puts_the_usual_home_network_first_and_the_public_last():
    ordered = ip_local.private_first(ip_local.candidate_addresses(hostname=lambda: "pc", resolve=addresses_from(
        "8.8.4.4", "10.0.0.7", "192.168.0.15", "172.20.1.9")))
    assert ordered == ["192.168.0.15", "10.0.0.7", "172.20.1.9", "8.8.4.4"]


def test_ip_local_without_a_network_gives_nothing_and_does_not_fail():
    def broken(host, port, family):
        raise OSError("sin red")

    assert ip_local.candidate_addresses(hostname=lambda: "pc", resolve=broken) == []


def test_ip_local_removes_repeated_addresses():
    found = ip_local.candidate_addresses(hostname=lambda: "pc", resolve=addresses_from("192.168.1.2", "192.168.1.2"))
    assert len(found) == 1


# --- eleccion de la escena de la demostracion, DEXSERVATORIO_DEMO_ESCENA ---

def test_without_the_variable_the_demo_uses_the_parade_scene():
    from scripts import video_demo
    assert settings.DEMO_SCENE_DEFAULT == "desfile"
    assert settings.resolve_demo_video({}) == ("desfile", Path("data") / "videos" / "demo_aves_desfile.mp4")
    assert settings.resolve_demo_video({settings.DEMO_SCENE_ENV: "  "})[0] == "desfile"
    assert video_demo.main({}) == 0


def test_actual_still_chooses_the_previous_video():
    assert settings.resolve_demo_video({settings.DEMO_SCENE_ENV: "Actual"}) == (
        "actual", Path("data") / "videos" / "demo_aves_v2.mp4")


def test_movimiento_chooses_the_moving_scene_video():
    assert settings.resolve_demo_video({settings.DEMO_SCENE_ENV: "Movimiento"}) == (
        "movimiento", Path("data") / "videos" / "demo_aves_movimiento.mp4")


def test_an_unknown_scene_is_refused_in_one_line(capsys):
    from scripts import video_demo
    with pytest.raises(ValueError, match="desfile o actual o movimiento"):
        settings.resolve_demo_video({settings.DEMO_SCENE_ENV: "otra"})
    assert video_demo.main({settings.DEMO_SCENE_ENV: "otra"}) == 1
    assert "desfile o actual o movimiento" in capsys.readouterr().err


def test_the_demo_bat_stops_with_a_clear_message_for_an_unknown_scene():
    # se detiene antes de revisar el puerto, no levanta nada
    env = {**os.environ, "DEXSERVATORIO_SIN_NAVEGADOR": "1", settings.DEMO_SCENE_ENV: "otra"}
    result = subprocess.run(["cmd", "/c", str(settings.BASE_DIR / "iniciar_demo.bat")], cwd=settings.BASE_DIR, env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 1
    assert "Revise DEXSERVATORIO_DEMO_ESCENA, solo puede ser desfile, actual o movimiento." in result.stdout
    assert "Iniciando el supervisor" not in result.stdout
