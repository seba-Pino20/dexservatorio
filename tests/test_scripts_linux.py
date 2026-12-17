import re
import shutil
import subprocess
from pathlib import Path

import pytest

from config import settings

SCRIPTS = ("iniciar_demo.sh", "iniciar_red.sh", "detener_demo.sh", "instalar_requisitos_jetson.sh", "instalar_requisitos_linux.sh")
BASH = shutil.which("bash")


def read(name):
    return (settings.BASE_DIR / name).read_bytes().decode("utf-8")


def code_lines(text):
    return [line for line in text.splitlines() if not line.lstrip().startswith("#")]


@pytest.mark.parametrize("name", SCRIPTS)
def test_linux_scripts_use_lf_bash_and_stop_on_unset_variables(name):
    raw = (settings.BASE_DIR / name).read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/usr/bin/env bash\n") and "\nset -u\n" in text
    # siempre trabajan desde su propia carpeta
    assert 'cd "$(dirname "$(readlink -f "$0")")"' in text


@pytest.mark.parametrize("name", SCRIPTS)
def test_linux_scripts_are_ascii_like_the_bat_files(name):
    read(name).encode("ascii")


@pytest.mark.parametrize("name", SCRIPTS)
def test_linux_scripts_have_valid_bash_syntax(name):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = subprocess.run([BASH, "-n", name], cwd=settings.BASE_DIR, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_gitattributes_keeps_sh_with_lf():
    assert re.search(r"(?m)^\*\.sh\s+text\s+eol=lf$", read(".gitattributes"))


def test_linux_demo_uses_the_demo_video_10_seconds_and_ignores_the_saved_origin():
    text = read("iniciar_demo.sh")
    assert 'export DEXSERVATORIO_VIDEO_SOURCE="data/videos/demo_aves_v2.mp4"' in text
    assert f"export {settings.IGNORE_STORED_SOURCE_ENV}=1" in text
    assert f"export {settings.ROTATION_ENV}=10" in text
    assert "cisne.mp4" not in text
    # el supervisor queda en su propia sesion y lo que escribe no ensucia la terminal
    assert 'setsid "$PY" -m scripts.supervisor' in text
    assert "DEXSERVATORIO_SIN_NAVEGADOR" in text and "xdg-open" in text


def test_linux_demo_reads_port_and_database_from_settings():
    text = read("iniciar_demo.sh")
    assert "settings.PORT" in text and "settings.DB_PATH" in text
    assert "8000" not in text and "dexservatorio.db" not in text


def test_linux_network_mode_is_only_in_its_own_script():
    red = read("iniciar_red.sh")
    assert f"export {settings.NETWORK_ENV}=1" in red and "./iniciar_demo.sh" in red and "scripts.ip_local" in red
    for name in ("iniciar_demo.sh", "detener_demo.sh", "instalar_requisitos_jetson.sh"):
        assert settings.NETWORK_ENV not in read(name)


def test_linux_stop_targets_only_the_project_processes_of_this_user():
    text = read("detener_demo.sh")
    assert "PATRON='scripts\\.(supervisor|iniciar_servidor)'" in text
    assert 'pkill -TERM -u "$YO" -f "$PATRON"' in text and 'pkill -KILL -u "$YO" -f "$PATRON"' in text
    assert "killall" not in text


def test_jetson_installer_uses_no_deps_system_tensorrt_and_never_sudo():
    text = read("instalar_requisitos_jetson.sh")
    assert "--no-deps -r requirements-jetson.txt" in text and "venv --system-site-packages .venv" in text
    assert "TORCH_WHL" in text and "TORCHVISION_WHL" in text
    # sudo solo aparece en los mensajes que dicen que instalar, nunca se ejecuta
    for line in code_lines(text):
        if "sudo" in line:
            assert "falla" in line or "echo" in line


def test_jetson_installer_defaults_to_the_jp61_python_310_wheels():
    text = read("instalar_requisitos_jetson.sh")
    assert "torch-2.10.0-cp310-cp310-linux_aarch64.whl" in text
    assert "torchvision-0.25.0-cp310-cp310-linux_aarch64.whl" in text
    assert "36.4*)" in text


def test_jetson_requirements_are_exact_and_without_torch_or_a_second_opencv():
    lines = [line for line in read("requirements-jetson.txt").splitlines() if line and not line.startswith("#")]
    assert all(re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][^\s]*", line) for line in lines)
    names = {line.split("==")[0].lower() for line in lines}
    assert not names & {"torch", "torchvision", "opencv-python"}
    assert "opencv-python-headless" in names and "exceptiongroup" in names
    assert "numpy==2.2.6" in lines


def test_linux_demo_without_virtual_environment_stops_with_a_clear_message(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    if (settings.BASE_DIR / ".venv" / "bin" / "python").exists():
        pytest.skip("este equipo tiene un entorno de linux")
    result = subprocess.run([BASH, "iniciar_demo.sh"], cwd=settings.BASE_DIR, capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 1
    assert "./instalar_requisitos_linux.sh en un PC" in result.stdout and "./instalar_requisitos_jetson.sh en un Jetson" in result.stdout


def test_windows_scripts_are_still_there():
    for name in ("iniciar_demo.bat", "iniciar_red.bat", "detener_demo.bat", "instalar_requisitos_cpu.bat"):
        assert (settings.BASE_DIR / name).is_file()


# --- arranque automatico con systemd ---

UNITS = ("scripts/linux/dexservatorio.service", "scripts/linux/dexservatorio-navegador.service")
SERVICE_SCRIPTS = ("scripts/linux/instalar_servicio.sh", "scripts/linux/quitar_servicio.sh")


@pytest.mark.parametrize("name", UNITS + SERVICE_SCRIPTS)
def test_systemd_files_use_lf_and_have_no_absolute_paths(name):
    raw = (settings.BASE_DIR / name).read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert Path.home().name not in text and "C:" not in text and "/home/" not in text


def test_units_are_templates_that_run_the_project_modules_from_the_venv():
    server, browser = (read(name) for name in UNITS)
    assert 'ExecStart="__RAIZ__/.venv/bin/python" -m scripts.supervisor' in server
    assert 'ExecStart="__RAIZ__/.venv/bin/python" -m scripts.navegador_quiosco' in browser
    assert "WorkingDirectory=__RAIZ__" in server and "WorkingDirectory=__RAIZ__" in browser
    assert "Restart=on-failure" in server and "KillMode=control-group" in server
    assert "WantedBy=graphical-session.target" in browser and "After=graphical-session.target dexservatorio.service" in browser
    # sin direcciones de video, el origen sale del archivo privado del usuario
    assert "rtsp://" not in server + browser and "DEXSERVATORIO_VIDEO_SOURCE=" not in server + browser
    for module in ("scripts/supervisor.py", "scripts/navegador_quiosco.py"):
        assert (settings.BASE_DIR / module).is_file()


def test_the_root_marker_appears_only_where_it_is_replaced():
    for name in UNITS:
        lines = [line for line in read(name).splitlines() if "__RAIZ__" in line]
        assert all(line.startswith(("WorkingDirectory=", "ExecStart=")) for line in lines)


def test_service_installer_is_manual_user_level_and_never_runs_sudo():
    text = read("scripts/linux/instalar_servicio.sh")
    assert "systemctl --user daemon-reload" in text and "systemctl --user enable" in text
    for line in code_lines(text):
        if "sudo" in line:
            assert line.strip().startswith("echo")
    for name in SCRIPTS:
        assert "instalar_servicio" not in read(name)


@pytest.mark.parametrize("name", SERVICE_SCRIPTS)
def test_service_scripts_have_valid_bash_syntax(name):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    assert subprocess.run([BASH, "-n", name], cwd=settings.BASE_DIR).returncode == 0


def test_service_installer_probe_renders_the_root_and_writes_nothing(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    import os
    import sys

    env = {**os.environ, "HOME": str(tmp_path), "PYTHON": Path(sys.executable).as_posix()}
    env.pop("XDG_CONFIG_HOME", None)
    result = subprocess.run([BASH, "scripts/linux/instalar_servicio.sh", "--probar"], cwd=settings.BASE_DIR, env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    root = settings.BASE_DIR.as_posix()
    assert f'ExecStart="{root}/.venv/bin/python" -m scripts.supervisor' in result.stdout
    assert "__RAIZ__" not in result.stdout and "Modo prueba" in result.stdout
    assert not any(tmp_path.iterdir())


def test_windows_package_does_not_take_the_linux_scripts():
    text = read("scripts/empaquetar.bat")
    assert '/XD __pycache__ linux' in text


# --- ruta docker ---

def run_jetson(args, tmp_path, release=None):
    import os

    env = {**os.environ, "PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "casa"), "MSYS2_ARG_CONV_EXCL": "*"}
    if release is not None:
        tegra = tmp_path / "nv_tegra_release"
        tegra.write_text(release, encoding="utf-8")
        env["NV_TEGRA_RELEASE"] = tegra.as_posix()
    else:
        env["NV_TEGRA_RELEASE"] = (tmp_path / "no_existe").as_posix()
    return subprocess.run([BASH, "iniciar_jetson.sh", *args], cwd=settings.BASE_DIR, env=env, capture_output=True,
                          text=True, timeout=60)


def test_jetson_launcher_is_lf_bash_and_uses_pinned_official_images():
    raw = (settings.BASE_DIR / "iniciar_jetson.sh").read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert 'VERSION_ULTRALYTICS="8.4.183"' in text
    assert 'BASE="ultralytics/ultralytics:${VERSION_ULTRALYTICS}-jetson-jetpack6"' in text
    assert "latest" not in text
    assert "--runtime nvidia" in text and "--network host" in text and '--user "$(id -u):$(id -g)"' in text
    assert '-v "$RAIZ:/dexservatorio:ro"' in text and '-v "$DATOS:/datos"' in text


def test_jetson_launcher_publishes_no_ports_and_mounts_the_local_time_read_only():
    # con --network host las peticiones llegan desde 127.0.0.1, un -p dejaria entrar a la red sin pasar por el filtro
    text = (settings.BASE_DIR / "iniciar_jetson.sh").read_text(encoding="utf-8")
    runs = [line for line in text.splitlines() if "docker run" in line]
    assert runs and any("--network host" in line for line in runs)
    for line in runs:
        assert re.search(r"\s(-p|-P|--publish|--publish-all)(\s|=)", line) is None
    assert "--publish" not in text
    assert "for ARCHIVO_HORA in /etc/localtime /etc/timezone; do" in text
    assert 'VOLUMENES+=(-v "$ARCHIVO_HORA:$ARCHIVO_HORA:ro")' in text


def test_dockerfile_builds_on_the_same_image_and_installs_without_deps():
    dockerfile = read("docker/Dockerfile.jetson")
    assert "ARG BASE=ultralytics/ultralytics:8.4.183-jetson-jetpack6" in dockerfile
    assert "pip install --no-deps -r /tmp/requirements-docker.txt" in dockerfile
    assert 'CMD ["python3", "-m", "scripts.supervisor"]' in dockerfile and "DEXSERVATORIO_DATOS=/datos" in dockerfile
    pins = dict(line.split("==") for line in read("docker/requirements-docker.txt").splitlines()
                if line and not line.startswith("#"))
    jetson = dict(line.split("==") for line in read("requirements-jetson.txt").splitlines()
                  if line and not line.startswith("#"))
    assert {"fastapi", "uvicorn", "starlette", "pydantic"} <= set(pins)
    assert all(jetson[name] == version for name, version in pins.items())
    assert not {"torch", "torchvision", "ultralytics", "opencv-python-headless"} & set(pins)


def test_jetson_launcher_reports_missing_docker_and_offers_cpu(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_jetson(["--probar"], tmp_path, "# R36 (release), REVISION: 4.3, GCID: 1, BOARD: generic\n")
    assert result.returncode == 1
    assert "JetPack: 6" in result.stdout and "Docker no esta instalado" in result.stdout
    assert "./iniciar_jetson.sh --cpu" in result.stdout


@pytest.mark.parametrize("release,version", [("# R35 (release), REVISION: 5.0\n", "5"), ("# R32 (release), REVISION: 7.4\n", "4")])
def test_jetson_launcher_refuses_jetpack_5_and_4_with_the_reason(tmp_path, release, version):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_jetson(["--probar"], tmp_path, release)
    assert result.returncode == 1 and f"JetPack {version} no sirve" in result.stdout and "Python 3.8" in result.stdout


def test_jetson_launcher_in_cpu_mode_without_docker_or_install_says_what_to_do(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_jetson(["--cpu", "--probar"], tmp_path, "# R36 (release), REVISION: 4.0\n")
    assert result.returncode == 1 and "No hay Docker ni instalacion nativa" in result.stdout


def test_jetson_launcher_without_jetpack_says_so(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_jetson(["--probar"], tmp_path)
    assert "No se reconoce el JetPack" in result.stdout


def test_service_installer_docker_mode_installs_only_the_browser_with_system_python(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    import os
    import sys

    env = {**os.environ, "HOME": str(tmp_path), "PYTHON": Path(sys.executable).as_posix()}
    result = subprocess.run([BASH, "scripts/linux/instalar_servicio.sh", "--probar", "--docker"], cwd=settings.BASE_DIR,
                            env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    # en git bash de windows la ruta /usr/bin/python3 llega convertida a la carpeta de git, en linux queda igual
    exec_lines = [line for line in result.stdout.splitlines() if line.startswith("ExecStart=")]
    assert len(exec_lines) == 1 and exec_lines[0].endswith("/usr/bin/python3 -m scripts.navegador_quiosco")
    assert ".venv" not in exec_lines[0]
    assert "scripts.supervisor" not in result.stdout


def test_kiosk_launcher_imports_without_psutil():
    import sys

    code = "import sys; sys.modules['psutil'] = None; import scripts.navegador_quiosco"
    assert subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR).returncode == 0


# --- diagnostico ---

def test_diagnosis_is_read_only_lf_and_never_installs_or_pulls():
    raw = (settings.BASE_DIR / "diagnostico_jetson.sh").read_bytes()
    assert b"\r" not in raw
    code = "\n".join(code_lines(raw.decode("utf-8")))
    for forbidden in ("sudo", "apt ", "apt-get", "pip install", "docker pull", "docker build"):
        assert forbidden not in code, forbidden
    # docker run --rm borra solo el contenedor de prueba, nunca se borra un archivo
    assert not re.search(r"(?<![-\w])rm\s", code)


def test_diagnosis_prints_one_block_with_every_item_even_without_a_jetson(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    import os

    tegra = tmp_path / "nv_tegra_release"
    tegra.write_text("# R36 (release), REVISION: 4.3, GCID: 1, BOARD: generic\n", encoding="utf-8")
    env = {**os.environ, "PATH": "/usr/bin:/bin", "NV_TEGRA_RELEASE": tegra.as_posix()}
    result = subprocess.run([BASH, "diagnostico_jetson.sh"], cwd=settings.BASE_DIR, env=env, capture_output=True,
                            text=True, timeout=60)
    assert result.returncode == 0
    lines = result.stdout.strip().splitlines()
    assert lines[0].startswith("=====") and lines[-1].startswith("=====")
    for label in ("Modelo:", "Jetson Linux (L4T): R36.4.3 (JetPack 6.1 o 6.2)", "Python del sistema:", "CUDA:",
                  "TensorRT:", "Memoria:", "Disco:", "Docker:", "Runtime nvidia en Docker:", "GPU:"):
        assert any(line.startswith(label) for line in lines), label


# --- revisiones de arranque e instalacion en los .sh ---

def test_linux_demo_checks_the_port_and_explains_and_cleans_up_when_the_server_does_not_start():
    text = read("iniciar_demo.sh")
    assert text.index("-m scripts.revisar_arranque puerto") < text.index("scripts.supervisor")
    timeout = text.index('echo "El servidor no respondio a tiempo."')
    rest = text[timeout:]
    assert rest.index("-m scripts.revisar_arranque causa") < rest.index("./detener_demo.sh") < rest.index("falla ")


def test_linux_demo_messages_say_what_to_do():
    text = read("iniciar_demo.sh")
    assert text.count("$COPIAR") == 3 and 'COPIAR="Copie de nuevo la carpeta completa del paquete."' in text
    assert "El .venv no funciona en este equipo" in text


def test_jetson_installer_checks_venv_and_internet_before_creating_or_downloading():
    text = read("instalar_requisitos_jetson.sh")
    check = text.index("--revisar-entorno")
    assert check < text.index("python3 -m venv") and check < text.index("pip install")
    assert '--url "$TORCH" --url "$TORCHVISION"' in text


@pytest.fixture
def linux_copy(tmp_path):
    # copia minima para ejecutar iniciar_demo.sh en bash, con un .venv/bin/python que llama al python de las pruebas
    import sys

    root = tmp_path / "paquete linux"
    shutil.copytree(settings.BASE_DIR / "config", root / "config", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "scripts").mkdir(parents=True)
    for name in ("revisar_python.py", "revisar_arranque.py"):
        shutil.copy2(settings.BASE_DIR / "scripts" / name, root / "scripts" / name)
    (root / "backend").mkdir()
    for name in ("__init__.py", "instancia.py"):
        shutil.copy2(settings.BASE_DIR / "backend" / name, root / "backend" / name)
    for name in ("iniciar_demo.sh", "detener_demo.sh"):
        shutil.copy2(settings.BASE_DIR / name, root / name)
    for name in ("models/modelo_aves_humedal.pt", "data/videos/demo_aves_v2.mp4", "frontend/dist/index.html", "data/base.db"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"x")
    python = root / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_bytes(('#!/usr/bin/env bash\nexec "%s" "$@"\n' % Path(sys.executable).as_posix()).encode("ascii"))
    return root


def run_linux_demo(root):
    import os

    env = {**os.environ, "DEXSERVATORIO_SIN_NAVEGADOR": "1", "MSYS2_ARG_CONV_EXCL": "*",
           settings.DB_PATH_ENV: str(root / "data" / "base.db"), "DEXSERVATORIO_DATOS": str(root / "datos")}
    return subprocess.run([BASH, "iniciar_demo.sh"], cwd=root, env=env, capture_output=True, text=True, timeout=120)


def test_linux_demo_stops_in_one_line_when_another_program_holds_the_port(linux_copy):
    import socket

    from scripts.revisar_arranque import port_open

    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    if port_open(settings.HOST, settings.PORT):
        pytest.skip("el puerto ya esta en uso, por ejemplo por una demostracion abierta")
    server = socket.socket()
    server.bind((settings.HOST, settings.PORT))
    server.listen()
    try:
        result = run_linux_demo(linux_copy)
    finally:
        server.close()
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"El puerto {settings.PORT} esta ocupado por" in result.stdout
    assert "Iniciando el supervisor" not in result.stdout


def test_linux_demo_with_a_venv_from_another_machine_says_what_to_do(linux_copy):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    (linux_copy / ".venv" / "bin" / "python").write_bytes(b"#!/usr/bin/env bash\necho 'No such file' >&2\nexit 127\n")
    result = run_linux_demo(linux_copy)
    assert result.returncode == 1
    assert "El .venv no funciona en este equipo. Cambiele el nombre o borrelo" in result.stdout


# --- instalar_requisitos_linux.sh, pc con linux x86_64 solo con cpu ---

def test_pc_installer_is_cpu_only_from_requirements_and_never_runs_sudo():
    text = read("instalar_requisitos_linux.sh")
    code = "\n".join(code_lines(text))
    assert "-m scripts.preparar_instalacion --forzar cpu" in code and "--index-url \"$DEX_INDICE\"" in code
    assert "--no-deps" in code and "requirements-jetson" not in code and "--forzar gpu" not in code
    assert not re.search(r"torch(vision)?==\d", code)
    # sudo solo aparece dentro de un mensaje, nunca se ejecuta
    assert all("sudo" not in line or "falla " in line for line in code.splitlines())


def test_pc_installer_only_removes_its_own_temporary_folder():
    code = "\n".join(code_lines(read("instalar_requisitos_linux.sh")))
    assert 'PLAN="$(mktemp -d)"' in code and "trap 'rm -rf \"$PLAN\"' EXIT" in code
    assert code.count("rm ") == 1


def test_pc_installer_checks_python_venv_and_internet_before_creating_anything():
    text = read("instalar_requisitos_linux.sh")
    created = text.index('-m venv .venv')
    for check in ("-m scripts.revisar_python", "import venv, ensurepip", '--forzar cpu "$PLAN"'):
        assert text.index(check) < created, check


def fake_commands(folder, **commands):
    # comandos falsos que van primero en el path de bash
    folder.mkdir()
    for name, body in commands.items():
        (folder / name).write_bytes(("#!/usr/bin/env bash\n" + body + "\n").encode("ascii"))
    return folder.as_posix()


def run_pc_installer(tmp_path, args=(), **commands):
    import os
    import sys

    real = Path(sys.executable).as_posix()
    commands = {"python3.12": f'exec "{real}" "$@"', **commands}
    folder = fake_commands(tmp_path / "falsos", **commands)
    env = {**os.environ, "MSYS2_ARG_CONV_EXCL": "*"}
    env["PATH"] = folder + os.pathsep + env["PATH"]
    return subprocess.run([BASH, "-c", 'export PATH="$1:$PATH"; shift; ./instalar_requisitos_linux.sh "$@"', "x",
                           folder, *args], cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, timeout=180)


def test_pc_installer_dry_run_lists_the_cpu_packages_and_changes_nothing(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    before = (settings.BASE_DIR / ".venv").exists()
    result = run_pc_installer(tmp_path, ["--probar"], uname='echo x86_64')
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert "Python 3." in out and "Se instala PyTorch para CPU" in out and "Modo prueba" in out
    assert "download.pytorch.org/whl/cpu" in out and "+cu" not in out and "ultralytics==" in out
    assert (settings.BASE_DIR / ".venv").exists() == before


def test_pc_installer_on_a_jetson_points_to_the_jetson_installer(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_pc_installer(tmp_path, ["--probar"], uname='echo aarch64')
    assert result.returncode == 1 and "En un NVIDIA Jetson se usa ./instalar_requisitos_jetson.sh" in result.stdout


def test_pc_installer_without_a_python_that_serves_says_what_to_do(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    # un python indicado que no sirve da el mensaje de una linea de revisar_python
    old = 'echo "Python 3.10.12 no sirve: se necesita Python 3.11 a 3.14"; exit 2'
    result = run_pc_installer(tmp_path, ["python3.10", "--probar"], uname='echo x86_64', **{"python3.10": old})
    assert result.returncode == 1 and "Python 3.10.12 no sirve" in result.stdout


def test_pc_installer_rejects_unknown_options(tmp_path):
    if BASH is None:
        pytest.skip("no hay bash en este equipo")
    result = run_pc_installer(tmp_path, ["--gpu"], uname='echo x86_64')
    assert result.returncode == 1 and "Opcion desconocida: --gpu" in result.stdout
