import argparse
import os
import statistics
import sys
import time

import cv2
import psutil

from backend.captura.fuente_video import open_capture
from backend.captura.origen import source_type
from backend.inferencia.modelo import select_model
from backend.plataforma import describe
from config import settings

DEMO_VIDEO = settings.BASE_DIR / "data" / "videos" / "demo_aves_v2.mp4"


def open_video(source):
    # se abre igual que en el programa, con tiempo de espera para camaras
    capture = open_capture(str(source), source_type(str(source)))
    if not capture.isOpened():
        raise OSError("No se pudo abrir el video")
    return capture


def summarize(window_fps, frames, seconds):
    # fps por ventanas de un segundo, el minimo es el peor segundo completo
    ordered = sorted(window_fps)
    return {
        "cuadros": frames,
        "segundos": round(seconds, 1),
        "fps_promedio": round(frames / seconds, 1) if seconds else 0.0,
        "fps_minimo": round(ordered[0], 1) if ordered else 0.0,
        "fps_p5": round(ordered[int(len(ordered) * 0.05)], 1) if ordered else 0.0,
        "fps_maximo": round(ordered[-1], 1) if ordered else 0.0,
        "fps_mediana": round(statistics.median(ordered), 1) if ordered else 0.0,
    }


def gpu_memory_mb():
    # memoria que reserva pytorch, con tensorrt la del motor no se ve aqui, en el jetson se mira con tegrastats
    try:
        import torch

        if torch.cuda.is_available():
            return round(torch.cuda.max_memory_reserved() / 2**20)
    except ImportError:
        pass
    return None


def measure(detector, source, seconds, report_every, clock=time.monotonic, out=print):
    # analiza cuadros del origen el tiempo pedido, todo en memoria, ningun cuadro se guarda
    capture = open_video(source)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    process = psutil.Process(os.getpid())
    process.cpu_percent(None)
    frames = 0
    window_frames = 0
    window_fps = []
    ram_peak = 0
    started = clock()
    window_start = started
    next_report = started + report_every
    try:
        while clock() - started < seconds:
            ok, frame = capture.read()
            if not ok:
                # un archivo se vuelve a empezar, como hace el programa con el video de prueba
                capture.release()
                capture = open_video(source)
                continue
            detector.detect(frame)
            frames += 1
            window_frames += 1
            now = clock()
            if now - window_start >= 1.0:
                window_fps.append(window_frames / (now - window_start))
                window_frames = 0
                window_start = now
                ram_peak = max(ram_peak, process.memory_info().rss)
            if now >= next_report:
                out(f"  {now - started:6.0f} s  {frames / (now - started):6.1f} FPS promedio")
                next_report += report_every
    finally:
        capture.release()
    result = summarize(window_fps, frames, clock() - started)
    result.update({
        "resolucion": f"{width}x{height}",
        "ram_mb_maxima": round(max(ram_peak, process.memory_info().rss) / 2**20),
        "cpu_porcentaje_promedio": round(process.cpu_percent(None) / psutil.cpu_count(), 1),
        "vram_pytorch_mb": gpu_memory_mb(),
    })
    return result


def main(argv=None, detector_loader=None):
    parser = argparse.ArgumentParser(description="Mide los cuadros por segundo de la deteccion en este equipo")
    parser.add_argument("--origen", default=None,
                        help="video o camara, por defecto DEXSERVATORIO_VIDEO_SOURCE o el video de prueba")
    parser.add_argument("--segundos", type=float, default=600, help="duracion, por defecto 600 s (10 minutos)")
    parser.add_argument("--cada", type=float, default=30, help="cada cuantos segundos muestra el avance")
    args = parser.parse_args(argv)

    source = args.origen or os.environ.get(settings.VIDEO_SOURCE_ENV, "").strip() or DEMO_VIDEO
    model_path, kind = select_model()
    if detector_loader is None:
        from backend.inferencia.detector import Detector

        detector_loader = Detector.load
    print(f"Plataforma: {describe()}")
    print(f"Modelo: {kind} ({model_path.name}), imgsz {settings.IMAGE_SIZE}, confianza {settings.CONFIDENCE_THRESHOLD}")
    detector = detector_loader(model_path)
    print(f"Dispositivo: {'GPU ' + str(detector.device) if detector.device != 'cpu' else 'CPU'}")
    print(f"Midiendo {args.segundos:.0f} s. En un Jetson conviene tener tegrastats abierto en otra terminal para ver la GPU")
    try:
        result = measure(detector, source, args.segundos, args.cada)
    except OSError as error:
        # el mensaje no lleva la direccion, que puede tener clave
        print(f"No se pudo medir: {error}", file=sys.stderr)
        return 1
    print("Resultado:")
    for key, value in result.items():
        print(f"  {key}: {value if value is not None else 'no disponible'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
