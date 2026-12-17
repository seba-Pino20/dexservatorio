import sqlite3
import tarfile
from pathlib import Path

import pytest

from config import settings
from scripts import empaquetar_linux as pack


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    missing = [name for name in pack.ROOT_FILES + pack.DATA_FILES if not (settings.BASE_DIR / name).is_file()]
    if missing:
        pytest.skip("faltan archivos para el paquete: " + ", ".join(missing))
    dest = tmp_path_factory.mktemp("paquetes") / "Dexservatorio_paquete_linux"
    return pack.build(dest)


def test_package_has_what_linux_needs(package):
    dest, archive, counts = package
    for name in ("iniciar_demo.sh", "iniciar_red.sh", "detener_demo.sh", "instalar_requisitos_jetson.sh",
                 "instalar_requisitos_linux.sh", "requirements.txt", "scripts/preparar_instalacion.py",
                 "requirements-jetson.txt", "requirements-jetson-exportar.txt", "README.md", "LEEME.txt",
                 "backend/plataforma.py", "config/settings.py", "docs/jetson.md", "scripts/supervisor.py",
                 "scripts/exportar_tensorrt.py", "scripts/medir_fps.py", "scripts/linux/dexservatorio.service",
                 "scripts/linux/instalar_servicio.sh", "frontend/dist/index.html", "data/semilla_especies.json",
                 "data/clases_modelo.json", "data/videos/demo_aves_v2.mp4", "data/videos/CREDITOS.md",
                 "models/modelo_aves_humedal.pt", "data/dexservatorio.db"):
        assert (dest / name).is_file(), name


def test_package_leaves_out_windows_development_and_private_files(package):
    dest = package[0]
    names = {p.relative_to(dest).as_posix() for p in dest.rglob("*")}
    for name in names:
        assert not name.endswith((".bat", ".ps1", ".pyc", ".engine", ".onnx")), name
        assert "__pycache__" not in name and not name.startswith((".venv", ".git", "tests", "frontend/src"))
        assert not name.endswith(("origen.bin", "origen.txt")) and "cisne.mp4" not in name
    # requirements.txt si va, lo usa instalar_requisitos_linux.sh en un pc x86
    assert "scripts/empaquetar_linux.py" not in names


def readme_package_line(destination, label):
    # la linea de la seccion de archivos de cada paquete que empieza con label, por ejemplo Paquete de Windows
    import re
    text = (destination / "README.md").read_text(encoding="utf-8")
    assert "## Archivos de cada paquete" in text and "empaquetar.bat" not in text
    line = next(line for line in text.splitlines() if line.startswith("- " + label))
    return re.findall(r"`([^`]+\.(?:bat|sh))`", line)


def test_the_package_readme_lists_the_linux_files_that_really_come(package):
    dest = package[0]
    names = readme_package_line(dest, "Paquete de Linux")
    assert names and all(name.endswith(".sh") and (dest / name).is_file() for name in names), names
    assert sorted(path.name for path in dest.glob("*.sh")) == sorted(names)


def test_package_database_is_clean_and_made_from_the_seed(package):
    dest, archive, counts = package
    assert counts == (6, 0)
    # con wal, ni la carpeta ni el .tar.gz deben llevar archivos -wal ni -shm sobrantes
    assert sorted(path.name for path in (dest / "data").glob("dexservatorio.db*")) == ["dexservatorio.db"]
    with tarfile.open(archive) as tar:
        assert not [name for name in tar.getnames() if name.endswith(("-wal", "-shm"))]
    with sqlite3.connect(dest / "data" / "dexservatorio.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0] == 0


def test_model_and_video_are_identical_copies(package):
    dest = package[0]
    for name in ("models/modelo_aves_humedal.pt", "data/videos/demo_aves_v2.mp4"):
        assert (dest / name).read_bytes() == (settings.BASE_DIR / name).read_bytes()


def test_archive_keeps_lf_and_execution_permissions(package):
    dest, archive, counts = package
    with tarfile.open(archive) as tar:
        members = {m.name: m for m in tar.getmembers()}
        assert all(name == "dexservatorio" or name.startswith("dexservatorio/") for name in members)
        for name in ("dexservatorio/iniciar_demo.sh", "dexservatorio/instalar_requisitos_linux.sh",
                     "dexservatorio/scripts/linux/instalar_servicio.sh"):
            assert members[name].mode == 0o755
            assert b"\r" not in tar.extractfile(members[name]).read()
        assert members["dexservatorio/config/settings.py"].mode == 0o644
        assert all(m.uid == 0 and m.uname == "" for m in members.values())


def test_package_never_overwrites(package, capsys):
    dest = package[0]
    assert pack.main([str(dest)]) == 1
    assert "Ya existe" in capsys.readouterr().err


def test_readme_of_the_package_explains_the_pc_and_the_jetson(package):
    text = (package[0] / "LEEME.txt").read_text(encoding="utf-8")
    assert "./instalar_requisitos_linux.sh" in text and "./instalar_requisitos_jetson.sh" in text


def test_package_text_has_no_paths_of_this_pc(package):
    dest = package[0]
    for path in dest.rglob("*"):
        if path.suffix in (".py", ".sh", ".md", ".txt", ".service", ".json"):
            text = path.read_text(encoding="utf-8")
            assert Path.home().name not in text and settings.BASE_DIR.parent.name not in text, path
