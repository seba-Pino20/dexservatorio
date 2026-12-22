import math
import os
import sys
from pathlib import Path

# raiz del repositorio, las rutas se calculan desde aqui para no escribir rutas absolutas
BASE_DIR = Path(__file__).resolve().parent.parent

_TRUE_VALUES = ("1", "true", "si", "sí", "yes")


def env_flag(name, environ=os.environ):
    # una variable de entorno de tipo si o no, solo 1, true, si o yes la encienden
    return environ.get(name, "").strip().lower() in _TRUE_VALUES


# variable de entorno que cambia la carpeta de datos del usuario
DATA_DIR_ENV = "DEXSERVATORIO_DATOS"


def resolve_user_data_dir(environ=os.environ, system=None):
    # por defecto %LOCALAPPDATA%\Dexservatorio, con DEXSERVATORIO_DATOS se usa esa carpeta tal cual
    custom = environ.get(DATA_DIR_ENV, "").strip()
    if custom:
        path = Path(os.path.expandvars(custom)).expanduser()
        # una ruta relativa se cuenta desde la raiz del repositorio, no desde donde se ejecute
        return path if path.is_absolute() else BASE_DIR / path
    if (system or sys.platform) == "win32":
        return Path(environ.get("LOCALAPPDATA", BASE_DIR / "data")) / "Dexservatorio"
    # en linux, por ejemplo en el jetson, la carpeta de datos de la aplicacion del usuario, ~/.local/share/dexservatorio
    xdg = environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path(environ.get("HOME", "~")).expanduser() / ".local" / "share"
    return base / "dexservatorio"


# carpeta de datos del usuario, fuera del repositorio, logs, origen cifrado, respaldos y perfil del navegador
USER_DATA_DIR = resolve_user_data_dir()

# confianza minima, de 0 a 1, para considerar valida una deteccion
CONFIDENCE_THRESHOLD = 0.70

# tiempo minimo entre dos registros de la misma especie
SIGHTING_WINDOW_SECONDS = 5 * 60

# segundos sin verse para que una pista ya confirmada salga de la lista, valor inicial, se calibra con video real
DETECTION_HOLD_SECONDS = 2.0

# seguimiento de aves, valores iniciales, se calibran con video real
# segundos que una misma ave debe llevar analizada para mostrarse y registrarse
TRACK_CONFIRM_SECONDS = 2.0
# segundos sin deteccion que una pista aun no confirmada tolera antes de descartarse
TRACK_GAP_SECONDS = 0.3
# solape minimo IoU para seguir a la misma ave con el mismo nombre, y con otro nombre
TRACK_MIN_IOU = 0.3
TRACK_MIN_IOU_OTHER_SPECIES = 0.5
# respaldo sin solape, distancia maxima entre centros, como fraccion de la diagonal del recuadro
TRACK_MAX_CENTER_DISTANCE = 0.5
# proporcion minima de los cuadros de la ventana que debe tener la especie ganadora para confirmar
# valor provisional, se calibra en la fase 5 con video de la camara real
TRACK_SPECIES_DOMINANCE = 0.70

# depuracion, con esta variable en 1 el video vuelve a llevar el cuadrado y el nombre de cada deteccion
# apagado por defecto, el seguimiento se dibuja en el navegador con los anillos
DEBUG_BOXES_ENV = "DEXSERVATORIO_DEPURAR_CUADROS"


def resolve_debug_boxes(environ=os.environ):
    return env_flag(DEBUG_BOXES_ENV, environ)


DEBUG_BOXES = resolve_debug_boxes()

# cada cuantos segundos cambia la ficha entre las aves detectadas, con la variable
# DEXSERVATORIO_ROTACION se cambia sin tocar el codigo, la demostracion usa 10
DEFAULT_ROTATION_SECONDS = 20
ROTATION_ENV = "DEXSERVATORIO_ROTACION"
ROTATION_MIN_SECONDS = 5
ROTATION_MAX_SECONDS = 60


def parse_rotation(environ=os.environ):
    # devuelve los segundos pedidos o lanza ValueError con el motivo, sin variable o vacia devuelve 20
    raw = environ.get(ROTATION_ENV, "").strip()
    if not raw:
        return DEFAULT_ROTATION_SECONDS
    rule = f"{ROTATION_ENV} debe ser un número de segundos entre {ROTATION_MIN_SECONDS} y {ROTATION_MAX_SECONDS}"
    try:
        seconds = float(raw)
    except ValueError:
        raise ValueError(f"{rule}, y se recibió '{raw}'") from None
    if not math.isfinite(seconds) or not ROTATION_MIN_SECONDS <= seconds <= ROTATION_MAX_SECONDS:
        raise ValueError(f"{rule}, y se recibió '{raw}'")
    return int(seconds) if seconds == int(seconds) else seconds


def resolve_rotation(environ=os.environ):
    # devuelve segundos y error, con un valor invalido los segundos son los de por defecto solo para poder
    # importar la configuracion, y el arranque se detiene con el error
    try:
        return parse_rotation(environ), None
    except ValueError as error:
        return DEFAULT_ROTATION_SECONDS, str(error)


ROTATION_SECONDS, ROTATION_ERROR = resolve_rotation()

# espera antes de reintentar la conexion con la camara
CAMERA_RETRY_SECONDS = 3

# tiempo maximo para abrir o leer un flujo de red antes de darlo por caido, valor inicial
CAMERA_READ_TIMEOUT_SECONDS = 5

# nombre de la variable de entorno con el origen del video, ruta de un .mp4, URL http(s):// o URL rtsp://
VIDEO_SOURCE_ENV = "DEXSERVATORIO_VIDEO_SOURCE"

# archivo con el origen del video cifrado con DPAPI, fuera del repositorio, si existe, el supervisor lo usa
ENCRYPTED_SOURCE_PATH = USER_DATA_DIR / "origen.bin"
# en linux, por ejemplo en el jetson, no hay dpapi, el origen va en este archivo con permisos 600, solo para el usuario
PRIVATE_SOURCE_PATH = USER_DATA_DIR / "origen.txt"

# velocidad de reproduccion de un archivo que no informa sus cuadros por segundo
FILE_DEFAULT_FPS = 25

# solo para medir el rendimiento: con esta variable en 1 un archivo de video se lee lo mas rapido posible,
# sin esperar su velocidad original, apagada por defecto y no se usa en ningun .bat ni .sh
UNPACED_VIDEO_ENV = "DEXSERVATORIO_SIN_LIMITE"


def resolve_unpaced_video(environ=os.environ):
    return env_flag(UNPACED_VIDEO_ENV, environ)


# video de la demostracion, iniciar_demo lo elige con esta variable, sin ella se usa la escena desfile
# desfile, en la escena final las aves llegan volando de a una y al final se quedan las 6 juntas
# actual es el video anterior, con las 6 juntas desde el inicio de la escena, y movimiento una version de prueba
DEMO_SCENE_ENV = "DEXSERVATORIO_DEMO_ESCENA"
DEMO_SCENE_DEFAULT = "desfile"
DEMO_VIDEOS = {
    "desfile": Path("data") / "videos" / "demo_aves_desfile.mp4",
    "actual": Path("data") / "videos" / "demo_aves_v2.mp4",
    "movimiento": Path("data") / "videos" / "demo_aves_movimiento.mp4",
}


def resolve_demo_video(environ=os.environ):
    # devuelve el nombre de la escena y la ruta del video, relativa a la carpeta del programa
    value = environ.get(DEMO_SCENE_ENV, "").strip().lower() or DEMO_SCENE_DEFAULT
    if value not in DEMO_VIDEOS:
        options = " o ".join(DEMO_VIDEOS)
        raise ValueError(f"{DEMO_SCENE_ENV} debe ser {options}, y vale {value!r}")
    return value, DEMO_VIDEOS[value]


# los cuadros por segundo del detector que ve la interfaz son el promedio del ultimo segundo
FPS_WINDOW_SECONDS = 1.0

HOST = "127.0.0.1"
PORT = 8000

# modo red, solo con esta variable en 1 el servidor escucha en todas las interfaces de la red local, para
# abrir la interfaz desde un telefono, expone el video y la API sin contrasena, asi que nunca es el valor por defecto
NETWORK_ENV = "DEXSERVATORIO_RED"
NETWORK_HOST = "0.0.0.0"


def resolve_listen_host(environ=os.environ):
    return NETWORK_HOST if env_flag(NETWORK_ENV, environ) else HOST


LISTEN_HOST = resolve_listen_host()

# pagina de estadisticas, por defecto solo responde a este equipo, desde la red solo con esta variable y la del modo red
STATS_NETWORK_ENV = "DEXSERVATORIO_ESTADISTICAS_RED"


def resolve_stats_from_network(environ=os.environ):
    return env_flag(STATS_NETWORK_ENV, environ) and env_flag(NETWORK_ENV, environ)


STATS_FROM_NETWORK = resolve_stats_from_network()
# archivo de la pagina dentro de frontend/dist, dias del grafico por dia y filas de la tabla de ultimos avistamientos
STATS_PAGE = "estadisticas.html"
STATS_DAYS = 30
STATS_RECENT_LIMIT = 50

# panel de administracion de las fichas, solo desde este equipo, nunca desde la red
ADMIN_PAGE = "admin.html"
# cabecera que exige el guardado, una pagina de otro sitio no la puede enviar sin permiso del servidor
ADMIN_HEADER = "X-Dexservatorio-Admin"
# nombres con que se puede pedir el panel, sin el puerto
ADMIN_HOSTS = ("127.0.0.1", "localhost", "::1")
# largo maximo de cada texto de la ficha, medido para que la ficha se lea completa en 1366x768
SPECIES_TEXT_LIMITS = {
    "nombre_comun": 40,
    "nombre_cientifico": 60,
    "familia": 40,
    "estado_conservacion": 40,
    "alimentacion": 80,
    "habitat": 120,
    # 200 y no 300, con la ficha al 27% del ancho 300 caracteres no entran en 1366x768
    "descripcion": 200,
}

# con esta variable en 1 el supervisor ignora el origen guardado y usa DEXSERVATORIO_VIDEO_SOURCE, lo usa la demostracion
IGNORE_STORED_SOURCE_ENV = "DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO"

MODEL_PATH = BASE_DIR / "models" / "modelo_aves_humedal.pt"

# motor de tensorrt del mismo modelo, se crea en el propio jetson con scripts.exportar_tensorrt, nunca va a git
ENGINE_PATH = BASE_DIR / "models" / "modelo_aves_humedal.engine"
# auto usa el motor si existe y el equipo es un jetson, si lo exige y no lo encuentra el arranque se detiene, no usa el .pt
TENSORRT_ENV = "DEXSERVATORIO_TENSORRT"

# variable de entorno que cambia la ruta de la base de avistamientos, por ejemplo, para correr pruebas sobre una copia
DB_PATH_ENV = "DEXSERVATORIO_BD"


def resolve_db_path(environ=os.environ):
    # por defecto data/dexservatorio.db, con DEXSERVATORIO_BD se usa esa ruta de archivo
    custom = environ.get(DB_PATH_ENV, "").strip()
    if custom:
        path = Path(os.path.expandvars(custom)).expanduser()
        return path if path.is_absolute() else BASE_DIR / path
    return BASE_DIR / "data" / "dexservatorio.db"


DB_PATH = resolve_db_path()

# espera maxima cuando la base esta ocupada por otra conexion, corta para no congelar la inferencia
DB_BUSY_TIMEOUT_SECONDS = 0.5

# datos de las especies, editables a mano
SEED_PATH = BASE_DIR / "data" / "semilla_especies.json"

# respaldo automatico de la base y la semilla, al iniciar, despues de cada guardado del panel /admin,
# cada 6 horas si la base cambio y al cerrar de forma ordenada
BACKUP_DIR = USER_DATA_DIR / "respaldos"
# copia extra en la red local, por ejemplo un NAS, con una ruta UNC como \\NAS\respaldos\dexservatorio
# la clave del NAS nunca va aqui, se deja en el Administrador de credenciales de Windows
BACKUP_NETWORK_ENV = "DEXSERVATORIO_RESPALDO_RED"
# copias que se conservan en las rotaciones inicio y admin, en el equipo y en la red, la periodica usa BACKUP_PERIODIC_KEEP
BACKUP_KEEP = 7
# al iniciar no se copia de nuevo si ya hay una copia de inicio verificada mas nueva que esto
BACKUP_START_INTERVAL_SECONDS = 60 * 60
# tiempo maximo de cada intento de envio a la red, un NAS apagado no debe colgar el respaldo
BACKUP_NETWORK_TIMEOUT_SECONDS = 5
# espera maxima del arranque por la copia local, despues el programa sigue aunque la copia no termine
BACKUP_START_WAIT_SECONDS = 2
# copia cada cierto tiempo mientras el programa corre y al cerrarlo, en su propia rotacion
BACKUP_PERIODIC_SECONDS = 6 * 60 * 60
BACKUP_PERIODIC_KEEP = 12
# con esta variable se baja el intervalo, solo para pruebas, nunca menos de BACKUP_PERIODIC_MIN_SECONDS
BACKUP_PERIODIC_ENV = "DEXSERVATORIO_RESPALDO_PERIODO"
BACKUP_PERIODIC_MIN_SECONDS = 10
# tope de la copia al cerrar, local y envio a la red juntos, el cierre nunca espera mas que esto
BACKUP_SHUTDOWN_LIMIT_SECONDS = 3
# al cerrar, uvicorn espera esto a que terminen el video y el seguimiento abiertos, despues los corta
# sin este tope una pestana abierta impedia llegar al cierre de la aplicacion y a su copia
SERVER_GRACEFUL_SHUTDOWN_SECONDS = 1


def resolve_backup_period(environ=os.environ):
    # segundos entre copias periodicas, un valor que no sirve deja las 6 horas
    value = environ.get(BACKUP_PERIODIC_ENV, "").strip()
    try:
        return max(BACKUP_PERIODIC_MIN_SECONDS, int(value)) if value else BACKUP_PERIODIC_SECONDS
    except ValueError:
        return BACKUP_PERIODIC_SECONDS


def resolve_backup_network(environ=os.environ):
    # ruta de red para las copias, vacia si no hay destino configurado
    value = environ.get(BACKUP_NETWORK_ENV, "").strip().strip('"')
    return Path(os.path.expandvars(value)) if value else None

# clases del modelo en orden, las exporta un script de la fase 2
CLASSES_PATH = BASE_DIR / "data" / "clases_modelo.json"

# carpeta de ajustes de ultralytics, dentro del proyecto e ignorada por git
ULTRALYTICS_CONFIG_DIR = BASE_DIR / "data" / "ajustes_ultralytics"

# carpeta con la interfaz web compilada, npm run build
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"

# tamano de la miniatura del ave que va en la ficha, valores iniciales
THUMBNAIL_WIDTH = 320
THUMBNAIL_HEIGHT = 240

# calidad JPEG del video y de las miniaturas, de 0 a 100, valor inicial
JPEG_QUALITY = 80

# tamano de analisis, imgsz, por defecto es el tamano con que se entreno el modelo, en GPU y en CPU, y no se elige solo
# con la variable DEXSERVATORIO_IMGSZ se cambia a mano, por ejemplo para probar 1280, debe ser multiplo de 32
DEFAULT_IMAGE_SIZE = 640
IMAGE_SIZE_ENV = "DEXSERVATORIO_IMGSZ"
IMAGE_SIZE_MIN = 320
IMAGE_SIZE_MAX = 2048
IMAGE_SIZE_STEP = 32


def parse_image_size(environ=os.environ):
    # devuelve el tamano pedido o lanza ValueError con el motivo, sin variable, o vacia, devuelve el valor por defecto
    raw = environ.get(IMAGE_SIZE_ENV, "").strip()
    if not raw:
        return DEFAULT_IMAGE_SIZE
    rule = f"{IMAGE_SIZE_ENV} debe ser un entero múltiplo de {IMAGE_SIZE_STEP} entre {IMAGE_SIZE_MIN} y {IMAGE_SIZE_MAX}"
    try:
        size = int(raw)
    except ValueError:
        raise ValueError(f"{rule}, y se recibió '{raw}'") from None
    if size % IMAGE_SIZE_STEP or not IMAGE_SIZE_MIN <= size <= IMAGE_SIZE_MAX:
        raise ValueError(f"{rule}, y se recibió {size}")
    return size


def resolve_image_size(environ=os.environ):
    # devuelve, tamano, error, con un valor invalido el tamano es el de por defecto solo para poder importar la
    # configuracion, y el arranque se detiene con el error, no se sigue con un tamano distinto al pedido
    try:
        return parse_image_size(environ), None
    except ValueError as error:
        return DEFAULT_IMAGE_SIZE, str(error)


IMAGE_SIZE, IMAGE_SIZE_ERROR = resolve_image_size()

# supervisor del servidor, valores iniciales, se calibran en las pruebas reales
# cada cuanto mira si el servidor termino o si hay que revisar su salud
SUPERVISOR_POLL_SECONDS = 1
# espera tras arrancar el servidor antes de empezar a revisar su salud, carga del modelo
HEALTH_STARTUP_GRACE_SECONDS = 60
HEALTH_CHECK_INTERVAL_SECONDS = 15
HEALTH_REQUEST_TIMEOUT_SECONDS = 5
# revisiones fallidas seguidas para reiniciar el servidor
HEALTH_FAILURES_TO_RESTART = 3
# un cuadro es reciente si se leyo hace menos de estos segundos
HEALTH_FRAME_RECENT_SECONDS = 10
# con cuadros recientes, la inferencia esta trabada si su ultima vez fue hace mas de estos segundos
HEALTH_INFERENCE_STALE_SECONDS = 30
# espera antes de reiniciar tras cada caida seguida, despues de la ultima se repite el ultimo valor
RESTART_BACKOFF_SECONDS = (5, 10, 30, 60)
# si el servidor funciono este tiempo, las caidas seguidas vuelven a contar desde cero
SUPERVISOR_STABLE_SECONDS = 300
# codigo de salida del servidor cuando se le pidio cerrar de forma ordenada con POST /api/cerrar
# el supervisor lo toma como detener y no lo reinicia, cualquier otro codigo se reinicia como siempre
STOP_EXIT_CODE = 10
# codigo de salida si uvicorn no llego a arrancar, por ejemplo con el puerto ocupado, el mismo de uvicorn.run
SERVER_STARTUP_FAILURE_EXIT_CODE = 3
# codigo de salida del servidor cuando no puede arrancar por un error de configuracion
# falta la fuente de las etiquetas, el origen del video, la base o el modelo, o las clases no coinciden
CONFIG_ERROR_EXIT_CODE = 2
# espera antes de reintentar tras ese codigo, cualquier otra caida usa las esperas cortas de arriba
CONFIG_ERROR_WAIT_SECONDS = 300
PROCESS_KILL_TIMEOUT_SECONDS = 10
# lanzador del navegador en modo quiosco, valores iniciales
# cada cuanto mira si el servidor ya responde antes de abrir el navegador
KIOSK_POLL_SECONDS = 2
# espera antes de volver a abrir el navegador si se cierra
KIOSK_RELAUNCH_SECONDS = 5
# perfil propio del navegador, fuera del repositorio, para que no restaure sesiones ni muestre avisos
KIOSK_PROFILE_DIR = USER_DATA_DIR / "navegador"
# tamano y cantidad de archivos de log del supervisor
LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 5

# auto usa la GPU si existe y la CPU si no, tambien acepta cpu o el numero de GPU, por ejemplo 0
DEVICE = "auto"
