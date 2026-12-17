import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from contextlib import closing
from pathlib import Path

from config import settings

# genera el paquete para linux, para el jetson y para un pc x86 solo con cpu, sin .venv, que se crea alla con
# instalar_requisitos_jetson.sh o instalar_requisitos_linux.sh
# se puede generar desde windows, deja una carpeta y un .tar.gz que conserva los permisos de ejecucion de los .sh
# no borra ni pisa nada, si el destino o el .tar.gz ya existen se detiene

ROOT_FILES = (
    "iniciar_jetson.sh", "diagnostico_jetson.sh", "iniciar_demo.sh", "iniciar_red.sh", "detener_demo.sh", "instalar_requisitos_jetson.sh",
    "instalar_requisitos_linux.sh", "requirements.txt", "requirements-jetson.txt", "requirements-jetson-exportar.txt", "README.md",
)
CODE_DIRS = ("backend", "config", "docs", "docker")
# scripts que no van al paquete de linux, son de windows o de quien empaqueta, tampoco ningun .bat ni .ps1
SKIP_SCRIPTS = {"instalar_tarea.ps1", "quitar_tarea.ps1", "empaquetar.bat", "empaquetar_linux.py"}
DATA_FILES = ("data/semilla_especies.json", "data/clases_modelo.json", "data/videos/demo_aves_v2.mp4",
              "data/videos/CREDITOS.md", "models/modelo_aves_humedal.pt", "frontend/dist/index.html")
# carpeta de arriba dentro del .tar.gz, ruta simple para systemd al descomprimirlo en la casa del usuario
TAR_ROOT = "dexservatorio"
LEEME = """Dexservatorio para Linux: NVIDIA Jetson con JetPack 6 y Python 3.10, o un PC x86_64 solo con CPU.
En un PC con Linux x86_64 (por ejemplo Ubuntu 24.04, que trae Python 3.12):
   tar -xzf <archivo del paquete>.tar.gz -C ~
   cd ~/dexservatorio y ./instalar_requisitos_linux.sh (necesita internet una vez, unos 300 MB)
   ./iniciar_demo.sh y para cerrar ./detener_demo.sh. Mas detalles en docs/instalacion.md, "Linux en un PC".
En un NVIDIA Jetson:
1. Copie el archivo .tar.gz del paquete al Jetson y descomprimalo en la casa del usuario del quiosco:
   tar -xzf <archivo del paquete>.tar.gz -C ~
   Queda en ~/dexservatorio con los permisos de ejecucion. Si copia la carpeta en vez del .tar.gz, ejecute:
   chmod +x ~/dexservatorio/*.sh ~/dexservatorio/scripts/linux/*.sh
2. Forma principal, con Docker: cd ~/dexservatorio y ./iniciar_jetson.sh --demo (la primera vez necesita internet
   o la imagen cargada desde un pendrive). Para cerrar: ./iniciar_jetson.sh --detener
3. Segunda opcion, sin Docker: ./instalar_requisitos_jetson.sh (necesita internet una vez) y ./iniciar_demo.sh.
   Para cerrar: ./detener_demo.sh
Exportar a TensorRT, arranque automatico y origen de la camara: docs/jetson.md.
"""


class PackageError(Exception):
    pass


def ignore_generated(directory, names):
    return [name for name in names if name == "__pycache__" or name.endswith(".pyc")]


def check_sources(base):
    missing = [name for name in ROOT_FILES + DATA_FILES if not (base / name).is_file()]
    if missing:
        raise PackageError("Faltan archivos para el paquete: " + ", ".join(missing))
    for name in ROOT_FILES:
        if name.endswith(".sh") and b"\r" in (base / name).read_bytes():
            raise PackageError(f"{name} tiene fin de linea de Windows, bash no lo ejecutaria")


def copy_tree(base, dest):
    for name in CODE_DIRS:
        shutil.copytree(base / name, dest / name, ignore=ignore_generated)
    shutil.copytree(base / "scripts", dest / "scripts",
                    ignore=lambda d, names: ignore_generated(d, names)
                    + [n for n in names if n in SKIP_SCRIPTS or n.endswith((".bat", ".ps1"))])
    shutil.copytree(base / "frontend" / "dist", dest / "frontend" / "dist")
    for name in ROOT_FILES + DATA_FILES[:5]:
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / name, dest / name)
    (dest / "LEEME.txt").write_bytes(LEEME.encode("utf-8"))


def create_clean_database(dest, python=sys.executable):
    # la base se crea desde la semilla, nunca se copia la de trabajo
    db = dest / "data" / "dexservatorio.db"
    env = {**os.environ, settings.DB_PATH_ENV: str(db)}
    subprocess.run([python, "-m", "scripts.cargar_semilla"], cwd=settings.BASE_DIR, env=env, check=True,
                   capture_output=True)
    # se cierra de verdad, with solo confirma, y con wal una conexion abierta deja -wal y -shm en el paquete
    with closing(sqlite3.connect(db)) as conn:
        counts = (conn.execute("SELECT COUNT(*) FROM especie").fetchone()[0],
                  conn.execute("SELECT COUNT(*) FROM avistamiento_log").fetchone()[0])
    if counts != (6, 0):
        raise PackageError(f"La base del paquete quedo con {counts[0]} especies y {counts[1]} avistamientos")
    return counts


def tar_filter(info):
    # permisos de linux, los .sh ejecutables, y sin dueno de este equipo
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    if info.isdir() or info.name.endswith(".sh"):
        info.mode = 0o755
    else:
        info.mode = 0o644
    return info


def build(dest, base=settings.BASE_DIR, python=sys.executable):
    dest = Path(dest)
    archive = dest.with_name(dest.name + ".tar.gz")
    for path in (dest, archive):
        if path.exists():
            raise PackageError(f"Ya existe {path}. Elija otro destino o cambiele el nombre, no se borra nada")
    check_sources(base)
    dest.mkdir(parents=True)
    copy_tree(base, dest)
    counts = create_clean_database(dest, python)
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(dest, arcname=TAR_ROOT, filter=tar_filter)
    return dest, archive, counts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genera el paquete para Linux (Jetson), sin .venv")
    parser.add_argument("destino", nargs="?", default=settings.BASE_DIR.parent / "Dexservatorio_paquete_linux",
                        help="carpeta de destino, por defecto Dexservatorio_paquete_linux junto a la del proyecto")
    args = parser.parse_args(argv)
    try:
        dest, archive, counts = build(args.destino)
    except (PackageError, subprocess.CalledProcessError) as error:
        print(f"El empaquetado se detuvo: {error}", file=sys.stderr)
        return 1
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()) / 2**20
    print(f"Base limpia: {counts[0]} especies y {counts[1]} avistamientos")
    print(f"Carpeta: {dest} ({size:.1f} MB)")
    print(f"Archivo: {archive} ({archive.stat().st_size / 2**20:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
