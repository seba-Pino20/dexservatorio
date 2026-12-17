import json

import pytest

from config import settings


def test_model_classes_match_seed():
    if not settings.CLASSES_PATH.exists():
        pytest.skip("Falta data/clases_modelo.json, se genera en la Fase 2")
    model_classes = json.loads(settings.CLASSES_PATH.read_text(encoding="utf-8"))["clases"]
    seed = json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))
    assert model_classes == [item["codigo_clase"] for item in seed]
