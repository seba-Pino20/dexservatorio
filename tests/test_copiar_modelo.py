import os

import pytest

from scripts import copiar_modelo
from scripts.copiar_modelo import copy_model, sha256_of

CONTENT = b"contenido de prueba del modelo" * 1000


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "original.pt"
    path.write_bytes(CONTENT)
    return path


def test_sha256_of_known_value(tmp_path):
    path = tmp_path / "abc.bin"
    path.write_bytes(b"abc")
    assert sha256_of(path) == "BA7816BF8F01CFEA414140DE5DAE2223B00361A396177A9CB410FF61F20015AD"


def test_copy_is_identical_and_source_is_untouched(source, tmp_path):
    before = os.stat(source)
    destination = tmp_path / "models" / "copia.pt"
    digest = copy_model(source, destination)
    after = os.stat(source)
    assert destination.read_bytes() == CONTENT
    assert digest == sha256_of(source) == sha256_of(destination)
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    assert source.read_bytes() == CONTENT


def test_existing_destination_is_not_overwritten(source, tmp_path):
    destination = tmp_path / "copia.pt"
    destination.write_bytes(b"otro contenido")
    with pytest.raises(FileExistsError):
        copy_model(source, destination)
    assert destination.read_bytes() == b"otro contenido"


def test_missing_source_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        copy_model(tmp_path / "no_existe.pt", tmp_path / "copia.pt")


def test_altered_copy_is_detected_and_removed(source, tmp_path, monkeypatch):
    def bad_copy(origin, target):
        with open(target, "wb") as file:
            file.write(b"copia alterada")

    monkeypatch.setattr(copiar_modelo.shutil, "copyfile", bad_copy)
    destination = tmp_path / "copia.pt"
    with pytest.raises(ValueError):
        copy_model(source, destination)
    assert not destination.exists()
    assert source.read_bytes() == CONTENT
