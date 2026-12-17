import pytest

from scripts.exportar_clases_modelo import build_classes_data


def test_classes_come_in_id_order():
    names = {2: "queltehue", 0: "cisne_de_cuello_negro", 1: "tagua_comun"}
    data = build_classes_data(names, "ABC123")
    assert data == {"clases": ["cisne_de_cuello_negro", "tagua_comun", "queltehue"], "sha256_modelo": "ABC123"}


def test_non_consecutive_ids_are_rejected():
    with pytest.raises(ValueError):
        build_classes_data({0: "a", 2: "b"}, "ABC123")
