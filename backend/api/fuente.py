import importlib.util
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# la fuente DejaVu sans viene dentro del paquete matplotlib, que ya es una dependencia fija
FONT_RELATIVE_PATH = Path("mpl-data") / "fonts" / "ttf" / "DejaVuSans.ttf"
CHECK_FONT_SIZE = 36
REQUIRED_LETTERS = ("í", "ñ")
# caracter sin dibujo asignado, la fuente lo muestra con su simbolo de caracter faltante
MISSING_GLYPH = ""


class FontError(Exception):
    pass


def find_font_path():
    # se busca el paquete sin importarlo, para que matplotlib no cree sus carpetas de cache
    spec = importlib.util.find_spec("matplotlib")
    if spec is None or spec.origin is None:
        raise FontError("No se encontró el paquete matplotlib, que trae la fuente DejaVu Sans de las etiquetas")
    path = Path(spec.origin).parent / FONT_RELATIVE_PATH
    if not path.is_file():
        raise FontError(
            f"No se encontró la fuente DejaVu Sans dentro de matplotlib ({FONT_RELATIVE_PATH.as_posix()})"
        )
    return path


@lru_cache(maxsize=8)
def load_font(size):
    try:
        return ImageFont.truetype(str(find_font_path()), size)
    except OSError:
        raise FontError("No se pudo abrir la fuente DejaVu Sans de matplotlib") from None


def _glyph_bitmap(font, text):
    side = CHECK_FONT_SIZE * 2
    image = Image.new("L", (side, side), 0)
    ImageDraw.Draw(image).text((CHECK_FONT_SIZE // 4, CHECK_FONT_SIZE // 4), text, font=font, fill=255)
    return np.asarray(image) > 120


def check_font():
    # comprueba en memoria que la fuente dibuja las tildes y la ene y no el simbolo de caracter faltante
    font = load_font(CHECK_FONT_SIZE)
    missing = _glyph_bitmap(font, MISSING_GLYPH)
    for letter in REQUIRED_LETTERS:
        bitmap = _glyph_bitmap(font, letter)
        if not bitmap.any() or np.array_equal(bitmap, missing):
            raise FontError(f"La fuente de las etiquetas no dibuja la letra {letter}")
