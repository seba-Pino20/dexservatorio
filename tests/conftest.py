import cv2
import pytest
from PIL import Image

from backend.db.connection import connect, create_tables


@pytest.fixture
def conn(tmp_path):
    connection = connect(tmp_path / "prueba.db")
    create_tables(connection)
    yield connection
    connection.close()


@pytest.fixture
def block_disk_writes(monkeypatch):
    # Cualquier intento de guardar una imagen o un video hace fallar la prueba
    def forbidden(*args, **kwargs):
        raise AssertionError("Se intentó guardar una imagen o un video en disco")

    monkeypatch.setattr(cv2, "imwrite", forbidden)
    monkeypatch.setattr(cv2, "VideoWriter", forbidden)
    monkeypatch.setattr(Image.Image, "save", forbidden)
