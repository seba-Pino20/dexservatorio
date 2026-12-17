import os

from backend.api.fuente import FontError, check_font
from backend.captura.origen import VideoSourceNotConfigured, get_video_source
from backend.inferencia.modelo import ENGINE_IMAGE_SIZE, ModelChoiceError, select_model
from config import settings


class StartupError(Exception):
    pass


def validate_classes(model_classes, db_codes):
    # las clases del modelo y los codigo_clase de la tabla especie deben ser los mismos
    only_in_model = sorted(set(model_classes) - set(db_codes))
    only_in_db = sorted(set(db_codes) - set(model_classes))
    if only_in_model or only_in_db:
        raise StartupError(
            "Las clases del modelo no coinciden con la tabla especie. "
            f"Solo en el modelo: {only_in_model or 'ninguna'}. Solo en la tabla: {only_in_db or 'ninguna'}"
        )


def preflight(environ=os.environ):
    # revisa lo necesario antes de cargar el modelo y devuelve el origen del video
    if settings.IMAGE_SIZE_ERROR:
        raise StartupError(settings.IMAGE_SIZE_ERROR)
    if settings.ROTATION_ERROR:
        raise StartupError(settings.ROTATION_ERROR)
    try:
        check_font()
    except FontError as error:
        raise StartupError(str(error)) from None
    try:
        source = get_video_source(environ)
    except VideoSourceNotConfigured as error:
        raise StartupError(str(error)) from None
    if not settings.DB_PATH.exists():
        raise StartupError("No existe la base de datos. Se crea con: python -m scripts.cargar_semilla")
    try:
        model_path, kind = select_model(environ)
    except ModelChoiceError as error:
        raise StartupError(str(error)) from None
    if kind == "tensorrt":
        if not model_path.exists():
            raise StartupError("No existe el motor de TensorRT en la carpeta models. Se crea en el Jetson con: "
                               "python -m scripts.exportar_tensorrt")
        if settings.IMAGE_SIZE != ENGINE_IMAGE_SIZE:
            raise StartupError(f"El motor de TensorRT se exporta con imgsz {ENGINE_IMAGE_SIZE} y se pidió "
                               f"{settings.IMAGE_SIZE}. Quite {settings.IMAGE_SIZE_ENV} o use {settings.TENSORRT_ENV}=no")
    elif not settings.MODEL_PATH.exists():
        raise StartupError("No existe el modelo en la carpeta models. Se copia con: python -m scripts.copiar_modelo")
    return source
