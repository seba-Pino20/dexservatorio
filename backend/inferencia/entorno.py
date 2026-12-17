import os

from config import settings


def load_yolo():
    # hay que preparar el entorno antes de importar ultralytics, porque al importarse
    # lee su configuracion y comprueba si hay internet
    config_dir = settings.ULTRALYTICS_CONFIG_DIR
    config_dir.mkdir(parents=True, exist_ok=True)
    os.environ["YOLO_CONFIG_DIR"] = str(config_dir)
    os.environ["YOLO_OFFLINE"] = "true"

    from ultralytics import YOLO
    from ultralytics import settings as yolo_settings

    # sin envio de datos de uso y con sus carpetas de trabajo dentro de la carpeta ignorada
    yolo_settings.update({
        "sync": False,
        "runs_dir": str(config_dir / "runs"),
        "weights_dir": str(config_dir / "weights"),
        "datasets_dir": str(config_dir / "datasets"),
    })
    return YOLO
