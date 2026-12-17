import argparse
import socket
import sys
import tempfile
from pathlib import Path

import numpy as np

from config import settings

MEDIA_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".mp4", ".avi", ".mov", ".mkv"}
SKIPPED_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
FRAMES = 5


def block_network(attempts, allowed_hosts):
    # Cada intento de conexión o de resolver un nombre se cuenta y falla, salvo los hosts permitidos
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_create = socket.create_connection
    original_getaddrinfo = socket.getaddrinfo
    original_gethostbyname = socket.gethostbyname

    def host_of(target):
        return target[0] if isinstance(target, (tuple, list)) else str(target)

    def guard(name, original):
        def wrapper(*args, **kwargs):
            target = args[1] if name in ("connect", "connect_ex") else args[0]
            host = host_of(target)
            if host in allowed_hosts:
                return original(*args, **kwargs)
            attempts.append(f"{name} -> {host}")
            raise OSError(f"Conexión bloqueada por la verificación ({name})")
        return wrapper

    socket.socket.connect = guard("connect", original_connect)
    socket.socket.connect_ex = guard("connect_ex", original_connect_ex)
    socket.create_connection = guard("create_connection", original_create)
    socket.getaddrinfo = guard("getaddrinfo", original_getaddrinfo)
    socket.gethostbyname = guard("gethostbyname", original_gethostbyname)


def snapshot_repo():
    files = {}
    for path in settings.BASE_DIR.rglob("*"):
        if path.is_file() and not SKIPPED_DIRS.intersection(path.parts):
            stat = path.stat()
            files[str(path.relative_to(settings.BASE_DIR))] = (stat.st_size, stat.st_mtime_ns)
    return files


def snapshot_temp_media():
    return {str(p) for p in Path(tempfile.gettempdir()).rglob("*") if p.suffix.lower() in MEDIA_SUFFIXES}


def main():
    parser = argparse.ArgumentParser(description="Demuestra que inferir no usa internet ni guarda archivos")
    parser.add_argument("--permitir", action="append", default=[], help="host permitido, por ejemplo la cámara local")
    args = parser.parse_args()

    attempts = []
    block_network(attempts, set(args.permitir))
    repo_before = snapshot_repo()
    media_before = snapshot_temp_media()

    # Se importa después de bloquear la red para contar también lo que pase al importar
    from backend.inferencia.detector import Detector

    detector = Detector.load()
    after_load = len(attempts)

    frame = np.random.default_rng(0).integers(0, 255, (720, 1280, 3), dtype=np.uint8)
    for _ in range(FRAMES):
        detector.detect(frame)
    total = len(attempts)

    repo_after = snapshot_repo()
    new_files = sorted(set(repo_after) - set(repo_before))
    changed_files = sorted(k for k in repo_before if k in repo_after and repo_before[k] != repo_after[k])
    new_media = sorted(snapshot_temp_media() - media_before)
    runs_folders = [str(p) for p in (Path.cwd() / "runs", settings.BASE_DIR / "runs") if p.exists()]

    print(f"Dispositivo de inferencia: {detector.device}")
    print(f"Intentos de conexión al importar y cargar el modelo: {after_load}")
    print(f"Intentos de conexión al inferir {FRAMES} cuadros: {total - after_load}")
    print(f"Total de intentos: {total}")
    for attempt in attempts:
        print(f"  intento: {attempt}")
    print(f"Archivos nuevos en el repositorio: {new_files if new_files else 'ninguno'}")
    print(f"Archivos modificados en el repositorio: {changed_files if changed_files else 'ninguno'}")
    print(f"Imágenes o videos nuevos en la carpeta temporal: {len(new_media)}")
    print(f"Carpetas runs: {runs_folders if runs_folders else 'ninguna'}")

    ok = total == 0 and not new_files and not new_media and not runs_folders
    print("Resultado:", "correcto" if ok else "FALLÓ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
