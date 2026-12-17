import argparse
import sys
import time

import numpy as np

from backend.inferencia.entorno import load_yolo
from backend.inferencia.modelo import ENGINE_IMAGE_SIZE
from backend.plataforma import describe, is_jetson
from config import settings


def check_tools():
    # devuelve una lista de problemas, vacia si se puede exportar
    problems = []
    try:
        import torch

        if not torch.cuda.is_available():
            problems.append("PyTorch no ve la GPU (torch.cuda.is_available() es False). Revise las ruedas de torch para JetPack")
    except ImportError:
        problems.append("Falta PyTorch. Ejecute ./instalar_requisitos_jetson.sh")
    for module, hint in (("tensorrt", "viene con JetPack, paquete python3-libnvinfer, y .venv debe tener acceso a los paquetes del sistema"),
                         ("onnx", "se instala con: .venv/bin/python -m pip install --no-deps -r requirements-jetson-exportar.txt"),
                         ("onnxslim", "se instala con: .venv/bin/python -m pip install --no-deps -r requirements-jetson-exportar.txt"),
                         ("onnxruntime", "se instala la rueda onnxruntime-gpu para JetPack que indica docs/jetson.md")):
        try:
            __import__(module)
        except ImportError:
            problems.append(f"Falta {module}, {hint}")
    return problems


def main(argv=None, jetson=is_jetson, tools=check_tools, yolo_loader=load_yolo):
    parser = argparse.ArgumentParser(
        description="Exporta el modelo a un motor de TensorRT en el propio Jetson, con imgsz 640 y precision FP16")
    parser.add_argument("--reemplazar", action="store_true", help="reemplaza un motor que ya exista")
    parser.add_argument("--forzar", action="store_true", help="exporta aunque el equipo no parezca un Jetson")
    args = parser.parse_args(argv)

    engine = settings.ENGINE_PATH
    weights = settings.MODEL_PATH
    if not args.forzar and not jetson():
        print("Este script se ejecuta en el Jetson: el motor de TensorRT solo sirve para la GPU donde se crea. "
              f"Este equipo es {describe()}", file=sys.stderr)
        return 1
    if engine.exists() and not args.reemplazar:
        print(f"Ya existe {engine.name}. Para crearlo de nuevo use --reemplazar", file=sys.stderr)
        return 1
    if not weights.exists():
        print("No existe el modelo en la carpeta models. Se copia con: python -m scripts.copiar_modelo", file=sys.stderr)
        return 1
    problems = tools()
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1

    YOLO = yolo_loader()
    model = YOLO(str(weights), task="detect")
    names = dict(model.names)
    # el onnx intermedio se borra solo si lo creo esta exportacion
    onnx_file = weights.with_suffix(".onnx")
    onnx_existed = onnx_file.exists()
    started = time.monotonic()
    print("Exportando a TensorRT, en un Jetson puede tardar varios minutos...")
    output = model.export(format="engine", imgsz=ENGINE_IMAGE_SIZE, quantize=16, device=0, batch=1,
                          dynamic=False, simplify=True)
    if not onnx_existed and onnx_file.exists():
        onnx_file.unlink()
    if str(output) != str(engine) and not engine.exists():
        print(f"La exportación no dejó el motor en {engine}", file=sys.stderr)
        return 1

    # se comprueba que el motor carga, detecta sobre un cuadro vacio en memoria y tiene las mismas clases
    exported = YOLO(str(engine), task="detect")
    exported.predict(np.zeros((ENGINE_IMAGE_SIZE, ENGINE_IMAGE_SIZE, 3), dtype=np.uint8), imgsz=ENGINE_IMAGE_SIZE,
                     device=0, verbose=False, save=False)
    if dict(exported.names) != names:
        print("Las clases del motor no coinciden con las del modelo .pt", file=sys.stderr)
        return 1
    print(f"Motor listo en models/{engine.name} en {time.monotonic() - started:.0f} s, con imgsz {ENGINE_IMAGE_SIZE}, "
          f"FP16 y las {len(names)} clases del modelo")
    print(f"El servidor lo usa solo en este Jetson. Para volver al .pt: {settings.TENSORRT_ENV}=no")
    return 0


if __name__ == "__main__":
    sys.exit(main())
