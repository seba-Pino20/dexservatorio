from dataclasses import dataclass

import numpy as np

from backend.inferencia.dispositivo import resolve_device
from backend.inferencia.entorno import load_yolo
from backend.inferencia.modelo import select_model
from config import settings


@dataclass(frozen=True)
class Detection:
    codigo_clase: str
    confidence: float  # de 0 a 1
    bbox: tuple  # x1, y1, x2, y2 en pixeles


class Detector:
    def __init__(self, model, device):
        self._model = model
        self.device = device

    @classmethod
    def load(cls, model_path=None, device_setting=settings.DEVICE):
        # sin ruta se elige el modelo, el .pt o, en un jetson, el motor de tensorrt si ya se exporto
        model_path = model_path or select_model()[0]
        YOLO = load_yolo()
        detector = cls(YOLO(str(model_path), task="detect"), resolve_device(device_setting))
        detector.warm_up()
        return detector

    @property
    def class_names(self):
        return list(self._model.names.values())

    def warm_up(self):
        # la primera inferencia es lenta, se hace con un cuadro vacio en memoria
        self.detect(np.zeros((settings.IMAGE_SIZE, settings.IMAGE_SIZE, 3), dtype=np.uint8))

    def detect(self, frame):
        # todo queda en memoria, ninguna opcion de guardado puede estar activa
        results = self._model.predict(
            frame,
            conf=settings.CONFIDENCE_THRESHOLD,
            imgsz=settings.IMAGE_SIZE,
            device=self.device,
            verbose=False,
            save=False,
            save_txt=False,
            save_crop=False,
        )
        boxes = results[0].boxes
        names = self._model.names
        detections = []
        for cls_id, conf, xyxy in zip(boxes.cls.tolist(), boxes.conf.tolist(), boxes.xyxy.tolist()):
            bbox = tuple(int(round(value)) for value in xyxy)
            detections.append(Detection(names[int(cls_id)], float(conf), bbox))
        return detections
