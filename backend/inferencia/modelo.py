import os

from backend.plataforma import is_jetson
from config import settings

# el motor de tensorrt se exporta con este tamano fijo, no sirve para otro imgsz
ENGINE_IMAGE_SIZE = 640
CHOICES = ("auto", "si", "no")


class ModelChoiceError(Exception):
    pass


def parse_choice(environ=os.environ):
    raw = environ.get(settings.TENSORRT_ENV, "").strip().lower()
    if not raw:
        return "auto"
    if raw not in CHOICES:
        raise ModelChoiceError(f"{settings.TENSORRT_ENV} debe ser auto, si o no, y se recibió '{raw}'")
    return raw


def select_model(environ=os.environ, jetson=is_jetson, engine=None, weights=None):
    # devuelve la ruta del modelo y su tipo, tensorrt o pytorch
    # auto usa el motor de tensorrt solo en un jetson y si ya se exporto, en windows sigue siendo siempre el .pt
    engine = engine or settings.ENGINE_PATH
    weights = weights or settings.MODEL_PATH
    choice = parse_choice(environ)
    if choice == "si" or (choice == "auto" and jetson() and engine.is_file()):
        return engine, "tensorrt"
    return weights, "pytorch"
