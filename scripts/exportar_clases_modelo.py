import json

from backend.inferencia.entorno import load_yolo
from config import settings
from scripts.copiar_modelo import sha256_of


def build_classes_data(names, sha256):
    # names es el diccionario {id, nombre} del modelo, la lista queda en orden de id
    if sorted(names) != list(range(len(names))):
        raise ValueError("Los id de clase del modelo no son consecutivos desde 0")
    return {"clases": [names[i] for i in sorted(names)], "sha256_modelo": sha256}


def main():
    YOLO = load_yolo()
    model = YOLO(str(settings.MODEL_PATH))
    data = build_classes_data(model.names, sha256_of(settings.MODEL_PATH))
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    settings.CLASSES_PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"Clases exportadas: {', '.join(data['clases'])}")


if __name__ == "__main__":
    main()
