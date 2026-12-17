import platform
import sys

# revisa la version de python antes de hacer cualquier otra cosa, solo usa la biblioteca estandar y una sintaxis
# antigua, sin f-strings, asi da su mensaje de una linea incluso con un python que no sirve para el resto del programa
# rangos segun las ruedas que existen para cada paquete fijado, ver docs/instalacion.md
# windows y pc x86, requirements.txt, de 3.11 a 3.14, menos 3.14.1, que networkx 3.6.1 excluye, probado con 3.12
# jetson arm64, requirements-jetson.txt y las ruedas de torch para jetpack 6, solo 3.10
TESTED = (3, 12)
EXCLUDED = ((3, 14, 1),)
DESKTOP_RANGE = ((3, 11), (3, 14))
JETSON_VERSION = (3, 10)


def is_arm64(machine=None):
    return (machine or platform.machine() or "").lower() in ("aarch64", "arm64")


def problem(version=None, machine=None):
    # devuelve el mensaje de una linea si esta version no sirve, o none si sirve
    major, minor, micro = tuple(version or sys.version_info)[:3]
    shown = "%d.%d.%d" % (major, minor, micro)
    if is_arm64(machine):
        if (major, minor) != JETSON_VERSION:
            return "Python %s no sirve en el Jetson: se necesita Python 3.10, el de JetPack 6, ver docs/jetson.md" % shown
        return None
    low, high = DESKTOP_RANGE
    if not low <= (major, minor) <= high or (major, minor, micro) in EXCLUDED:
        return ("Python %s no sirve: se necesita Python 3.11 a 3.14 (sin 3.14.1), el programa esta probado con %d.%d"
                % (shown, TESTED[0], TESTED[1]))
    return None


def exit_if_unsupported(version=None, machine=None, stream=None):
    message = problem(version, machine)
    if message:
        (stream or sys.stderr).write(message + "\n")
        # el mismo codigo que un error de configuracion, el supervisor no reintenta seguido
        raise SystemExit(2)


def main():
    message = problem()
    if message:
        sys.stdout.write(message + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
