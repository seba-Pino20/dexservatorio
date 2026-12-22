import base64

import cv2
import numpy as np
import pytest
from PIL import ImageFont

from backend.api import imagen
from backend.api.fuente import load_font
from backend.api.imagen import (
    BOX_COLOR_BGR, LABEL_BACKGROUND_RGB, draw_detections, encode_jpeg, label_text, make_thumbnail,
    render_label, to_data_uri,
)
from backend.inferencia.detector import Detection
from config import settings

pytestmark = pytest.mark.usefixtures("block_disk_writes")

NAMES = {"cisne_de_cuello_negro": "Cisne de Cuello Negro", "martin_pescador": "Martín Pescador Grande"}
NOTDEF = ""  # carácter sin dibujo, la fuente muestra su símbolo de carácter faltante


def blank(height=720, width=1280):
    return np.zeros((height, width, 3), dtype=np.uint8)


def det(code="cisne_de_cuello_negro", confidence=0.85, bbox=(100, 200, 300, 400)):
    return Detection(code, confidence, bbox)


def decode(jpeg):
    return cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)


# --- recuadros y etiquetas ---

def test_original_frame_is_not_modified_and_shape_is_kept():
    frame = blank()
    original = frame.copy()
    annotated = draw_detections(frame, [det()], NAMES)
    assert np.array_equal(frame, original)
    assert annotated is not frame
    assert annotated.shape == frame.shape and annotated.dtype == frame.dtype


def test_no_detections_gives_an_identical_copy():
    frame = blank()
    annotated = draw_detections(frame, [], NAMES)
    assert np.array_equal(annotated, frame) and annotated is not frame


def test_box_is_drawn_with_its_color_and_is_not_filled():
    annotated = draw_detections(blank(), [det(bbox=(100, 200, 300, 400))], NAMES)
    assert tuple(annotated[300, 100]) == BOX_COLOR_BGR
    assert tuple(annotated[200, 200]) == BOX_COLOR_BGR
    assert not annotated[300, 200].any()


def test_label_is_drawn_just_above_the_box():
    annotated = draw_detections(blank(), [det(bbox=(100, 200, 300, 400))], NAMES)
    label = render_label(label_text(NAMES["cisne_de_cuello_negro"], 0.85), max(imagen.MIN_FONT_SIZE, 720 // imagen.FONT_SIZE_DIVISOR))
    height, width = label.shape[:2]
    region = annotated[200 - height:200, 100:100 + width]
    assert np.array_equal(region, label)


def test_label_goes_inside_the_box_when_it_touches_the_top_edge():
    annotated = draw_detections(blank(), [det(bbox=(50, 0, 250, 100))], NAMES)
    assert annotated[1:20, 52:80].any()
    assert tuple(annotated[5, 51]) == tuple(LABEL_BACKGROUND_RGB[::-1])


def test_label_is_moved_to_fit_at_the_right_and_bottom_edges():
    frame = blank(200, 300)
    annotated = draw_detections(frame, [det(bbox=(290, 190, 299, 199))], NAMES)
    assert annotated.shape == frame.shape
    assert annotated[:, 150:].any()


def test_boxes_outside_the_frame_do_not_fail():
    frame = blank(100, 100)
    annotated = draw_detections(frame, [det(bbox=(-50, -50, 500, 500))], NAMES)
    # mismo tamano, el cuadro original sin tocar y la etiqueta dibujada dentro del cuadro
    assert annotated.shape == frame.shape
    assert not frame.any()
    assert annotated.any()


def test_unknown_class_uses_its_code_as_name():
    with_name = draw_detections(blank(), [det()], NAMES)
    without_name = draw_detections(blank(), [det()], {})
    assert not np.array_equal(with_name, without_name)


def test_label_text_has_name_and_percentage():
    assert label_text("Loica", 0.7) == "Loica 70%"
    assert label_text("Martín Pescador Grande", 0.856) == "Martín Pescador Grande 86%"


def test_font_is_a_real_font_that_draws_accents_and_enye():
    assert isinstance(load_font(24), ImageFont.FreeTypeFont)
    for letter in ("í", "ñ", "Ñ", "ó", "Í", "é", "ú", "á", "Á"):
        assert not np.array_equal(render_label(letter, 36), render_label(NOTDEF, 36)), letter
    # El acento agrega tinta respecto de la letra sin acento
    assert (render_label("í", 36) != render_label("i", 36)).any()
    assert (render_label("ñ", 36) != render_label("n", 36)).any()


def test_cached_labels_cannot_be_modified_and_repeat_exactly():
    label = render_label("Loica 70%", 24)
    with pytest.raises(ValueError):
        label[0, 0, 0] = 1
    first = draw_detections(blank(), [det()], NAMES)
    second = draw_detections(blank(), [det()], NAMES)
    assert np.array_equal(first, second)


# --- miniatura ---

def test_thumbnail_has_the_fixed_size_and_is_a_valid_jpeg():
    frame = blank()
    frame[200:400, 100:300] = (0, 0, 255)
    jpeg = make_thumbnail(frame, (100, 200, 300, 400))
    assert jpeg[:2] == b"\xff\xd8" and jpeg[-2:] == b"\xff\xd9"
    image = decode(jpeg)
    assert image.shape == (settings.THUMBNAIL_HEIGHT, settings.THUMBNAIL_WIDTH, 3)
    center = image[settings.THUMBNAIL_HEIGHT // 2, settings.THUMBNAIL_WIDTH // 2]
    assert center[2] > 200 and center[0] < 60


@pytest.mark.parametrize("bbox", [(100, 100, 700, 160), (100, 100, 160, 600), (10, 10, 12, 12)])
def test_thumbnail_keeps_the_fixed_size_for_any_box_shape(bbox):
    image = decode(make_thumbnail(blank(), bbox))
    assert image.shape == (settings.THUMBNAIL_HEIGHT, settings.THUMBNAIL_WIDTH, 3)


def test_thumbnail_is_not_stretched():
    frame = blank()
    frame[100:130, 100:700] = (255, 255, 255)
    image = decode(make_thumbnail(frame, (100, 100, 700, 130)))
    # Una franja muy ancha deja barras de fondo arriba y abajo
    assert image[2, settings.THUMBNAIL_WIDTH // 2].max() < 80
    assert image[settings.THUMBNAIL_HEIGHT // 2, settings.THUMBNAIL_WIDTH // 2].min() > 150


def test_thumbnail_clips_boxes_that_leave_the_frame():
    image = decode(make_thumbnail(blank(100, 100), (60, 60, 400, 400)))
    assert image.shape == (settings.THUMBNAIL_HEIGHT, settings.THUMBNAIL_WIDTH, 3)


@pytest.mark.parametrize("bbox", [(500, 500, 600, 600), (50, 50, 50, 90), (-20, -20, -5, -5)])
def test_thumbnail_of_an_empty_area_is_none(bbox):
    assert make_thumbnail(blank(100, 100), bbox) is None


# --- imagen de espera ---

def test_no_signal_image_has_fixed_size_text_and_is_cached():
    jpeg = imagen.no_signal_jpeg()
    image = decode(jpeg)
    assert image.shape == (imagen.NO_SIGNAL_HEIGHT, imagen.NO_SIGNAL_WIDTH, 3)
    assert image.max() > 200
    assert imagen.no_signal_jpeg() is jpeg


# --- JPEG y datos para el JSON ---

def test_encode_jpeg_is_in_memory_and_valid():
    jpeg = encode_jpeg(blank(48, 64))
    assert isinstance(jpeg, bytes) and jpeg[:2] == b"\xff\xd8"
    assert decode(jpeg).shape == (48, 64, 3)


def test_data_uri_roundtrip():
    jpeg = encode_jpeg(blank(8, 8))
    uri = to_data_uri(jpeg)
    assert uri.startswith("data:image/jpeg;base64,")
    assert base64.b64decode(uri.split(",", 1)[1]) == jpeg
