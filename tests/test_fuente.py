import importlib.util
from pathlib import Path

import matplotlib
import numpy as np
import pytest
from PIL import ImageFont

from backend.api import fuente
from backend.api.fuente import FontError, check_font, find_font_path


@pytest.fixture(autouse=True)
def clear_font_cache():
    fuente.load_font.cache_clear()
    yield
    fuente.load_font.cache_clear()


def test_font_file_is_inside_the_matplotlib_package():
    path = find_font_path()
    assert path.name == "DejaVuSans.ttf" and path.is_file()
    assert Path(matplotlib.__file__).parent in path.parents


def test_no_absolute_path_is_written_in_the_source():
    source = Path(fuente.__file__).read_text(encoding="utf-8")
    assert str(find_font_path()) not in source
    assert "Users" not in source and ":\\" not in source


def test_missing_matplotlib_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    with pytest.raises(FontError, match="matplotlib"):
        find_font_path()


def test_missing_font_file_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(fuente, "FONT_RELATIVE_PATH", Path("no") / "existe.ttf")
    with pytest.raises(FontError, match="DejaVu Sans"):
        find_font_path()


def test_unreadable_font_gives_a_clear_error(monkeypatch):
    def broken(path, size):
        raise OSError("archivo dañado")

    monkeypatch.setattr(ImageFont, "truetype", broken)
    with pytest.raises(FontError, match="No se pudo abrir"):
        fuente.load_font(20)


def test_check_font_passes_with_the_real_font():
    assert check_font() is None
    # la fuente real dibuja la ene distinta del simbolo de caracter faltante
    font = fuente.load_font(fuente.CHECK_FONT_SIZE)
    assert not np.array_equal(fuente._glyph_bitmap(font, "ñ"), fuente._glyph_bitmap(font, fuente.MISSING_GLYPH))


def test_check_font_fails_when_the_font_cannot_draw_the_accent_and_enye(monkeypatch):
    # La fuente integrada de Pillow no tiene estas letras y las dibuja como carácter faltante
    monkeypatch.setattr(fuente, "load_font", lambda size: ImageFont.load_default(size))
    with pytest.raises(FontError, match="no dibuja la letra"):
        check_font()
