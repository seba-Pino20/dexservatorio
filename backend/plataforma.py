import platform
import sys
from pathlib import Path

# archivos que solo existen en un jetson, el primero lo deja jetpack y el segundo es el nombre de la placa
TEGRA_RELEASE = Path("/etc/nv_tegra_release")
DEVICE_MODEL = Path("/proc/device-tree/model")


def is_windows(system=None):
    return (system or sys.platform) == "win32"


def is_linux(system=None):
    return (system or sys.platform).startswith("linux")


def is_jetson(system=None, release=TEGRA_RELEASE, model=DEVICE_MODEL):
    # un jetson es linux con el archivo de version de tegra o con jetson en el nombre de la placa
    if not is_linux(system):
        return False
    if release.is_file():
        return True
    try:
        return "jetson" in model.read_text(encoding="utf-8", errors="ignore").lower()
    except OSError:
        return False


def describe(system=None, machine=None):
    # texto corto para el log, por ejemplo windows amd64 o jetson aarch64
    arch = (machine or platform.machine() or "?").lower()
    if is_windows(system):
        name = "windows"
    elif is_jetson(system):
        name = "jetson"
    elif is_linux(system):
        name = "linux"
    else:
        name = system or sys.platform
    return f"{name} {arch}"
