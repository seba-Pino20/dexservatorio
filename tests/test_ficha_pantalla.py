# la ficha infantil vista en un navegador de verdad, la app real con un pipeline falso, una base temporal desde la
# semilla y edge sin ventana, se revisan las 6 fichas en 1920x1080 y 1366x768, que no desborden ni salgan del panel
# y que el recuadro del video quede solo sobre la especie de la ficha
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest
import uvicorn

from backend.api.app import create_app
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from backend.procesos import kill_tree
from config import settings

EDGE_CANDIDATES = (
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
)
SCREENS = ((1920, 1080), (1366, 768))
VIDEO = (1280, 720)
# la especie de la ficha a la izquierda del video y otra a la derecha, asi se sabe cual quedo encuadrada
LEFT_BOX = [100, 250, 400, 450]
RIGHT_BOX = [880, 250, 1180, 450]


def find_edge():
    for path in EDGE_CANDIDATES:
        if path.is_file():
            return path
    found = shutil.which("msedge")
    return Path(found) if found else None


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def thumbnail():
    # una miniatura ancha como las que salen del video, solo en memoria
    image = np.zeros((170, 300, 3), dtype=np.uint8)
    image[:] = (120, 160, 90)
    cv2.circle(image, (150, 85), 50, (30, 30, 30), -1)
    return cv2.imencode(".jpg", image)[1].tobytes()


class ScreenPipeline:
    def __init__(self):
        self.birds = []
        self.tracking_data = {"secuencia": 0, "ancho": VIDEO[0], "alto": VIDEO[1], "pistas": []}

    def show(self, code, other):
        self.birds = [{"codigo_clase": code, "confidence": 0.9, "thumbnail": thumbnail()}]
        sequence = self.tracking_data["secuencia"] + 1
        self.tracking_data = {
            "secuencia": sequence, "ancho": VIDEO[0], "alto": VIDEO[1],
            "pistas": [
                {"id": sequence * 10 + 1, "estado": "confirmada", "edad": 5.0, "visible": True, "bbox": LEFT_BOX, "clase": code},
                {"id": sequence * 10 + 2, "estado": "confirmada", "edad": 5.0, "visible": True, "bbox": RIGHT_BOX, "clase": other},
            ],
        }

    def snapshot(self):
        return {"video_status": "ok", "fps": 30.0, "birds": list(self.birds)}

    def latest_jpeg(self):
        return 0, None

    def tracking(self):
        return self.tracking_data

    def subscribe(self, callback):
        return lambda: None

    def health(self):
        return {}

    def start(self):
        pass

    def stop(self):
        pass


class Cdp:
    # cliente minimo del protocolo de depuracion de edge, sin dependencias nuevas
    def __init__(self, url):
        host, path = url[len("ws://"):].split("/", 1)
        name, port = host.split(":")
        self.sock = socket.create_connection((name, int(port)), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        buffer = b""
        while b"\r\n\r\n" not in buffer:
            buffer += self.sock.recv(4096)
        self.rest = buffer.split(b"\r\n\r\n", 1)[1]
        self.counter = 0

    def _take(self, size):
        while len(self.rest) < size:
            self.rest += self.sock.recv(1 << 20)
        data, self.rest = self.rest[:size], self.rest[size:]
        return data

    def _read(self):
        payload = b""
        while True:
            first, second = self._take(2)
            size = second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._take(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._take(8))[0]
            payload += self._take(size)
            if first & 0x80:
                return json.loads(payload)

    def send(self, method, params=None):
        self.counter += 1
        data = json.dumps({"id": self.counter, "method": method, "params": params or {}}).encode()
        head = bytearray([0x81])
        if len(data) < 126:
            head.append(0x80 | len(data))
        elif len(data) < 65536:
            head.append(0x80 | 126)
            head += struct.pack(">H", len(data))
        else:
            head.append(0x80 | 127)
            head += struct.pack(">Q", len(data))
        mask = os.urandom(4)
        self.sock.sendall(bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        while True:
            message = self._read()
            if message.get("id") == self.counter:
                return message

    def evaluate(self, expression):
        result = self.send("Runtime.evaluate", {"expression": expression, "returnByValue": True})
        return result["result"]["result"].get("value")


MEASURE = """(() => {
  const panel = document.querySelector('.side-panel').getBoundingClientRect();
  const card = document.querySelector('.bird-panel.is-visible .kid-card');
  if (!card) return null;
  const name = card.querySelector('.kid-name .sr-only') || card.querySelector('.kid-name');
  const parts = [...card.children].map((el) => {
    const r = el.getBoundingClientRect();
    return { cls: el.className, top: r.top, bottom: r.bottom, left: r.left, right: r.right };
  });
  const clipped = [...card.querySelectorAll('p, h1, h3')].filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.className || el.tagName);
  const area = document.querySelector('.video-area').getBoundingClientRect();
  const boxes = [...document.querySelectorAll('[data-box]')].map((g) => Number(g.dataset.cx));
  return {
    name: name.textContent, overflow: card.scrollHeight > card.clientHeight + 1,
    panel: { top: panel.top, bottom: panel.bottom, left: panel.left, right: panel.right },
    parts, clipped, frameH: card.querySelector('.kid-frame').getBoundingClientRect().height,
    nameFont: parseFloat(getComputedStyle(card.querySelector('.kid-name')).fontSize),
    areaW: area.width, boxes,
  };
})()"""


@pytest.fixture(scope="module")
def screen(tmp_path_factory):
    edge = find_edge()
    if edge is None:
        pytest.skip("no hay edge en este equipo")
    if not (settings.FRONTEND_DIST_DIR / "index.html").is_file():
        pytest.skip("falta la interfaz compilada, npm run build dentro de frontend")
    folder = tmp_path_factory.mktemp("ficha")
    seed = folder / "semilla_especies.json"
    shutil.copy2(settings.SEED_PATH, seed)
    db = folder / "base.db"
    conn = connect(db)
    create_tables(conn)
    load_species(conn, seed)
    conn.close()

    pipeline = ScreenPipeline()
    port = free_port()
    assert port != settings.PORT
    app = create_app(pipeline, db_path=db, dist_dir=settings.FRONTEND_DIST_DIR, seed_path=seed)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)

    debug_port = free_port()
    browser = subprocess.Popen([
        str(edge), "--headless=new", f"--remote-debugging-port={debug_port}", f"--user-data-dir={folder / 'perfil'}",
        "--hide-scrollbars", "--no-first-run", "about:blank",
    ])
    try:
        page = None
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{debug_port}/json", timeout=1))
                page = next(tab for tab in tabs if tab["type"] == "page")
                break
            except Exception:
                time.sleep(0.1)
        assert page is not None, "edge no abrio su puerto de depuracion"
        cdp = Cdp(page["webSocketDebuggerUrl"])
        # con menos movimiento la ficha aparece completa de inmediato, el espacio que ocupa es el mismo
        cdp.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
        yield cdp, pipeline, f"http://127.0.0.1:{port}/"
    finally:
        # edge sin ventana se vuelve a lanzar a si mismo y no todos sus procesos quedan como hijos, se cierra el arbol
        # y ademas todo proceso que use la carpeta de perfil de esta prueba, asi no queda ninguno corriendo
        kill_tree(browser.pid)
        close_profile(folder / "perfil")
        server.should_exit = True
        thread.join(10)


def close_profile(profile):
    import psutil

    marker = str(profile).lower()
    for _ in range(20):
        left = []
        for process in psutil.process_iter(["name", "cmdline"]):
            try:
                if "msedge" in (process.info["name"] or "").lower() and marker in " ".join(process.info["cmdline"] or []).lower():
                    left.append(process)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if not left:
            return
        for process in left:
            try:
                process.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        time.sleep(0.2)


def species_list():
    return json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))


def wait_for(cdp, expected_name):
    last = None
    for _ in range(80):
        last = cdp.evaluate(MEASURE)
        if last and last["name"] == expected_name and len(last["boxes"]) > 0:
            return last
        time.sleep(0.1)
    return last


@pytest.mark.parametrize("width, height", SCREENS)
def test_the_six_sheets_fit_without_overflow_and_the_box_follows_the_sheet(screen, width, height):
    cdp, pipeline, url = screen
    cdp.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})
    species = species_list()
    for index, item in enumerate(species):
        other = species[(index + 1) % len(species)]["codigo_clase"]
        pipeline.show(item["codigo_clase"], other)
        cdp.send("Page.navigate", {"url": url})
        result = wait_for(cdp, item["nombre_comun"])
        where = f"{item['codigo_clase']} en {width}x{height}"
        assert result and result["name"] == item["nombre_comun"], where
        # nada se corta ni pide desplazamiento
        assert not result["overflow"], where
        assert result["clipped"] == [], where
        panel = result["panel"]
        for part in result["parts"]:
            assert part["top"] >= panel["top"] - 1 and part["bottom"] <= panel["bottom"] + 1, (where, part["cls"])
            assert part["left"] >= panel["left"] - 1 and part["right"] <= panel["right"] + 1, (where, part["cls"])
        # la foto no queda aplastada y el nombre sigue siendo grande
        assert result["frameH"] >= 70, where
        assert result["nameFont"] >= 34, where
        # el recuadro va solo sobre el ave de la ficha, que esta a la izquierda del video
        assert len(result["boxes"]) == 1, where
        assert result["boxes"][0] < result["areaW"] / 2, where
