import base64
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw

from backend.api.fuente import load_font
from config import settings

# aspecto de los recuadros, con colores de alto contraste
BOX_COLOR_BGR = (0, 235, 255)
LABEL_BACKGROUND_RGB = (20, 30, 35)
LABEL_TEXT_RGB = (255, 255, 255)
MIN_BOX_THICKNESS = 2
BOX_THICKNESS_DIVISOR = 480
MIN_FONT_SIZE = 16
FONT_SIZE_DIVISOR = 30
THUMBNAIL_MARGIN = 0.15
THUMBNAIL_BACKGROUND_BGR = (35, 30, 20)
NO_SIGNAL_WIDTH = 640
NO_SIGNAL_HEIGHT = 360
NO_SIGNAL_FONT_SIZE = 32
NO_SIGNAL_TEXT = "Sin señal de video"


@lru_cache(maxsize=512)
def render_label(text, font_size):
    # las etiquetas se repiten entre cuadros, por eso se guardan ya dibujadas
    font = load_font(font_size)
    ascent, descent = font.getmetrics()
    pad = max(2, font_size // 4)
    width = int(font.getlength(text)) + 2 * pad
    image = Image.new("RGB", (width, ascent + descent + 2 * pad), LABEL_BACKGROUND_RGB)
    ImageDraw.Draw(image).text((pad, pad), text, font=font, fill=LABEL_TEXT_RGB)
    label = np.ascontiguousarray(np.asarray(image)[:, :, ::-1])
    label.flags.writeable = False
    return label


def label_text(name, confidence):
    return f"{name} {round(confidence * 100)}%"


def _paste_label(frame, label, x, y):
    height, width = frame.shape[:2]
    label_h, label_w = label.shape[:2]
    top = y - label_h
    if top < 0:
        top = min(y, max(height - label_h, 0))
    left = min(max(x, 0), max(width - label_w, 0))
    h = min(label_h, height - top)
    w = min(label_w, width - left)
    if h > 0 and w > 0:
        frame[top:top + h, left:left + w] = label[:h, :w]


def draw_detections(frame, detections, display_names):
    # devuelve una copia con los recuadros, el cuadro original no se toca
    annotated = frame.copy()
    height, width = annotated.shape[:2]
    thickness = max(MIN_BOX_THICKNESS, width // BOX_THICKNESS_DIVISOR)
    font_size = max(MIN_FONT_SIZE, height // FONT_SIZE_DIVISOR)
    for detection in detections:
        x1, y1, x2, y2 = detection.bbox
        cv2.rectangle(annotated, (x1, y1), (x2, y2), BOX_COLOR_BGR, thickness)
        name = display_names.get(detection.codigo_clase, detection.codigo_clase)
        label = render_label(label_text(name, detection.confidence), font_size)
        _paste_label(annotated, label, x1, y1)
    return annotated


def encode_jpeg(frame):
    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, settings.JPEG_QUALITY])
    if not ok:
        raise RuntimeError("No se pudo codificar el cuadro como JPEG")
    return buffer.tobytes()


def make_thumbnail(frame, bbox):
    # recorta el ave con un margen y la ajusta al tamano fijo sin deformarla
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = bbox
    margin_x = int((x2 - x1) * THUMBNAIL_MARGIN)
    margin_y = int((y2 - y1) * THUMBNAIL_MARGIN)
    x1, y1 = max(0, x1 - margin_x), max(0, y1 - margin_y)
    x2, y2 = min(width, x2 + margin_x), min(height, y2 + margin_y)
    if x2 <= x1 or y2 <= y1:
        return None

    crop = frame[y1:y2, x1:x2]
    target_w, target_h = settings.THUMBNAIL_WIDTH, settings.THUMBNAIL_HEIGHT
    scale = min(target_w / crop.shape[1], target_h / crop.shape[0])
    new_w = max(1, round(crop.shape[1] * scale))
    new_h = max(1, round(crop.shape[0] * scale))
    method = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(crop, (new_w, new_h), interpolation=method)

    canvas = np.full((target_h, target_w, 3), THUMBNAIL_BACKGROUND_BGR, dtype=np.uint8)
    top, left = (target_h - new_h) // 2, (target_w - new_w) // 2
    canvas[top:top + new_h, left:left + new_w] = resized
    return encode_jpeg(canvas)


@lru_cache(maxsize=1)
def no_signal_jpeg():
    # se muestra mientras todavia no llega ningun cuadro de la camara
    frame = np.full((NO_SIGNAL_HEIGHT, NO_SIGNAL_WIDTH, 3), THUMBNAIL_BACKGROUND_BGR, dtype=np.uint8)
    label = render_label(NO_SIGNAL_TEXT, NO_SIGNAL_FONT_SIZE)
    top = (NO_SIGNAL_HEIGHT - label.shape[0]) // 2
    left = (NO_SIGNAL_WIDTH - label.shape[1]) // 2
    frame[top:top + label.shape[0], left:left + label.shape[1]] = label
    return encode_jpeg(frame)


def to_data_uri(jpeg_bytes):
    return "data:image/jpeg;base64," + base64.b64encode(jpeg_bytes).decode("ascii")
