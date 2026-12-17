import ctypes
import os
import stat
import sys

try:
    from ctypes import wintypes
    _DWORD = wintypes.DWORD
except (ImportError, ValueError):
    # fuera de windows este modulo puede no importarse, dpapi no se usa ahi
    wintypes = None
    _DWORD = ctypes.c_uint32

from config import settings

# datos extra que se mezclan al cifrar, no son secretos, solo atan el archivo a esta aplicacion
ENTROPY = b"dexservatorio-origen-video"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SourceError(Exception):
    pass


class DataBlob(ctypes.Structure):
    _fields_ = [("cbData", _DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data):
    buffer = ctypes.create_string_buffer(data, len(data))
    return DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _apply(name, data, entropy):
    # DPAPI cifra con las credenciales del usuario de windows, solo ese usuario en este equipo puede descifrar
    if sys.platform != "win32":
        raise SourceError("El cifrado DPAPI solo existe en Windows")
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    function = getattr(crypt32, name)
    pointer = ctypes.POINTER(DataBlob)
    function.restype = wintypes.BOOL
    if name == "CryptProtectData":
        function.argtypes = [pointer, wintypes.LPCWSTR, pointer, ctypes.c_void_p, ctypes.c_void_p,
                             wintypes.DWORD, pointer]
    else:
        function.argtypes = [pointer, ctypes.POINTER(wintypes.LPWSTR), pointer, ctypes.c_void_p, ctypes.c_void_p,
                             wintypes.DWORD, pointer]
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    source, source_buffer = _blob(data)
    extra, extra_buffer = _blob(entropy)
    result = DataBlob()
    ok = function(ctypes.byref(source), None, ctypes.byref(extra), None, None,
                  CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result))
    if not ok:
        action = "cifrar" if name == "CryptProtectData" else "descifrar"
        raise SourceError(f"No se pudo {action} el origen del video con DPAPI")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


def encrypt(data, entropy=ENTROPY):
    return _apply("CryptProtectData", data, entropy)


def decrypt(blob, entropy=ENTROPY):
    return _apply("CryptUnprotectData", blob, entropy)


def uses_dpapi(system=None):
    # en windows el origen va cifrado con dpapi, en linux, por ejemplo en el jetson, en un archivo privado
    return (system or sys.platform) == "win32"


def default_path(system=None):
    return settings.ENCRYPTED_SOURCE_PATH if uses_dpapi(system) else settings.PRIVATE_SOURCE_PATH


def _write_private(target, data):
    # la carpeta y el archivo quedan solo para este usuario, 700 y 600, y se escribe de una vez con un archivo
    # temporal para que nunca quede un origen a medias
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(target.parent, stat.S_IRWXU)
    temporary = target.with_name(target.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name == "posix":
            os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(temporary, target)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise


def _check_private(target):
    # en linux el archivo no esta cifrado, asi que se niega a usarlo si otro usuario podria leerlo
    if os.name != "posix":
        return
    info = target.stat()
    if info.st_uid != os.geteuid():
        raise SourceError("El archivo del origen guardado pertenece a otro usuario")
    if info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SourceError(f"El archivo del origen guardado lo pueden leer otros usuarios. Corrija con: chmod 600 {target}")


def save_source(text, path=None, system=None):
    text = text.strip()
    if not text:
        raise SourceError("El origen del video está vacío")
    target = path or default_path(system)
    if uses_dpapi(system):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encrypt(text.encode("utf-8")))
    else:
        _write_private(target, text.encode("utf-8"))


def load_source(path=None, system=None):
    # devuelve none si no hay origen guardado, si no se puede descifrar, avisa sin mostrar nada del contenido
    target = path or default_path(system)
    if not target.is_file():
        return None
    try:
        if uses_dpapi(system):
            return decrypt(target.read_bytes()).decode("utf-8")
        _check_private(target)
        return target.read_bytes().decode("utf-8").strip() or None
    except UnicodeDecodeError:
        raise SourceError("El origen guardado no tiene un formato válido") from None
