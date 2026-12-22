import asyncio
import base64
import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.api import app as app_module
from backend.api.app import BOUNDARY, create_app, mjpeg_part, mjpeg_stream, sse_event, tracking_stream
from backend.api.imagen import encode_jpeg, no_signal_jpeg
from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from config import settings

SWAN = "cisne_de_cuello_negro"
COOT = "tagua_comun"


class FakePipeline:
    def __init__(self, birds=(), status="ok", fps=12.34, jpeg=None, jpeg_id=0):
        self.birds = list(birds)
        self.status = status
        self.fps = fps
        self.jpeg = jpeg
        self.jpeg_id = jpeg_id
        self.started = False
        self.stopped = False
        self.tracking_data = {"secuencia": 0, "ancho": None, "alto": None, "pistas": []}
        self.subscribers = []
        self.health_data = {
            "ultimo_cuadro_utc": "2026-11-17 12:00:00",
            "ultima_inferencia_utc": "2026-11-17 12:00:01",
            "segundos_desde_ultimo_cuadro": 0.4,
            "segundos_desde_ultima_inferencia": 0.3,
        }

    def snapshot(self):
        return {"video_status": self.status, "fps": self.fps, "birds": list(self.birds)}

    def latest_jpeg(self):
        return self.jpeg_id, self.jpeg

    def tracking(self):
        return self.tracking_data

    def subscribe(self, callback):
        self.subscribers.append(callback)
        return lambda: self.subscribers.remove(callback)

    def notify(self):
        # Lo que haría el pipeline al publicar un cuadro nuevo. Corre en otro hilo, como el real
        for callback in list(self.subscribers):
            callback()

    def health(self):
        return self.health_data

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "api.db"
    conn = connect(path)
    create_tables(conn)
    load_species(conn, settings.SEED_PATH)
    conn.close()
    return path


def small_jpeg(value=100):
    return encode_jpeg(np.full((24, 32, 3), value, dtype=np.uint8))


def bird(code=SWAN, confidence=0.85, thumbnail=None):
    return {"codigo_clase": code, "confidence": confidence, "thumbnail": thumbnail}


def seed():
    return {item["codigo_clase"]: item for item in json.loads(settings.SEED_PATH.read_text(encoding="utf-8"))}


def client_for(pipeline, db_path, dist_dir=settings.FRONTEND_DIST_DIR):
    return TestClient(create_app(pipeline, db_path=db_path, dist_dir=dist_dir))


# --- /api/aves ---

def test_json_has_rotation_status_fps_and_the_bird_sheet_from_sqlite(db_path):
    thumbnail = small_jpeg()
    pipeline = FakePipeline([bird(SWAN, 0.85, thumbnail)], status="ok", fps=12.34)
    response = client_for(pipeline, db_path).get("/api/aves")
    assert response.status_code == 200
    body = response.json()
    assert body["rotation_seconds"] == settings.ROTATION_SECONDS
    assert body["video_status"] == "ok"
    assert body["fps_informativo"] == 12.3
    [item] = body["aves"]
    expected = seed()[SWAN]
    for field, value in expected.items():
        assert item[field] == value
    assert item["confianza"] == 0.85
    assert item["miniatura"].startswith("data:image/jpeg;base64,")
    assert base64.b64decode(item["miniatura"].split(",", 1)[1]) == thumbnail


def test_empty_list_when_there_are_no_birds(db_path):
    body = client_for(FakePipeline(), db_path).get("/api/aves").json()
    assert body["aves"] == []
    assert body["rotation_seconds"] == settings.ROTATION_SECONDS


def test_video_status_is_passed_through(db_path):
    body = client_for(FakePipeline(status="reconectando"), db_path).get("/api/aves").json()
    assert body["video_status"] == "reconectando"


def test_bird_without_thumbnail_has_null(db_path):
    item = client_for(FakePipeline([bird()]), db_path).get("/api/aves").json()["aves"][0]
    assert item["miniatura"] is None


def test_order_of_the_birds_is_kept(db_path):
    pipeline = FakePipeline([bird(COOT, 0.9), bird(SWAN, 0.8)])
    codes = [item["codigo_clase"] for item in client_for(pipeline, db_path).get("/api/aves").json()["aves"]]
    assert codes == [COOT, SWAN]


def test_class_missing_from_the_table_is_skipped(db_path):
    pipeline = FakePipeline([bird("ave_desconocida"), bird(SWAN)])
    codes = [item["codigo_clase"] for item in client_for(pipeline, db_path).get("/api/aves").json()["aves"]]
    assert codes == [SWAN]


def test_sheet_is_read_from_sqlite_on_every_request(db_path):
    client = client_for(FakePipeline([bird()]), db_path)
    assert client.get("/api/aves").json()["aves"][0]["descripcion"] == seed()[SWAN]["descripcion"]
    conn = connect(db_path)
    conn.execute("UPDATE especie SET descripcion = 'Texto nuevo' WHERE codigo_clase = ?", (SWAN,))
    conn.commit()
    conn.close()
    assert client.get("/api/aves").json()["aves"][0]["descripcion"] == "Texto nuevo"


def test_responses_are_not_cached(db_path):
    assert client_for(FakePipeline(), db_path).get("/api/aves").headers["cache-control"] == "no-store"


# --- /api/salud ---

def test_health_returns_only_the_last_frame_and_last_inference_times(db_path):
    response = client_for(FakePipeline(), db_path).get("/api/salud")
    assert response.status_code == 200
    assert response.json() == {
        "ultimo_cuadro_utc": "2026-11-17 12:00:00",
        "ultima_inferencia_utc": "2026-11-17 12:00:01",
        "segundos_desde_ultimo_cuadro": 0.4,
        "segundos_desde_ultima_inferencia": 0.3,
    }
    assert response.headers["cache-control"] == "no-store"


def test_health_has_null_values_before_any_frame(db_path):
    pipeline = FakePipeline()
    pipeline.health_data = {key: None for key in pipeline.health_data}
    body = client_for(pipeline, db_path).get("/api/salud").json()
    assert set(body.values()) == {None}


def test_health_works_even_if_the_database_is_missing(tmp_path):
    client = client_for(FakePipeline(), tmp_path / "no_existe.db")
    assert client.get("/api/salud").status_code == 200


def test_health_only_accepts_reads(db_path):
    client = client_for(FakePipeline(), db_path)
    assert client.post("/api/salud").status_code == 405


# --- caché de la interfaz compilada ---

@pytest.fixture
def frontend_client(db_path, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id='root'></div>", encoding="utf-8")
    (dist / "assets" / "index-AbC123.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    return client_for(FakePipeline(), db_path, dist_dir=dist)


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_index_html_is_always_revalidated(frontend_client, path):
    response = frontend_client.get(path)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


def test_files_with_a_hash_in_the_name_can_stay_in_cache(frontend_client):
    response = frontend_client.get("/assets/index-AbC123.js")
    assert response.status_code == 200
    assert "max-age=31536000" in response.headers["cache-control"]
    assert "immutable" in response.headers["cache-control"]


def test_other_root_files_are_revalidated_because_their_name_has_no_hash(frontend_client):
    assert frontend_client.get("/favicon.svg").headers["cache-control"] == "no-cache"


def test_index_html_can_still_answer_not_modified(frontend_client):
    first = frontend_client.get("/")
    again = frontend_client.get("/", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


def test_the_api_and_video_keep_not_storing_anything(db_path, tmp_path):
    client = client_for(FakePipeline(jpeg=small_jpeg(), jpeg_id=1), db_path, dist_dir=tmp_path / "sin_compilar")
    assert client.get("/api/aves").headers["cache-control"] == "no-store"
    assert client.get("/api/salud").headers["cache-control"] == "no-store"


# --- rutas y arranque ---

def test_all_routes_are_under_api_or_video(db_path):
    paths = [route.path for route in create_app(FakePipeline(), db_path=db_path).routes]
    assert "/video" in paths and "/api/aves" in paths and "/api/seguimiento" in paths
    # las unicas paginas fuera de /api son estadisticas y administracion, que solo responden a este equipo
    assert all(path in ("", "/", "/video", "/estadisticas", "/admin") or path.startswith("/api/") for path in paths)


def test_serves_compiled_frontend_at_root_without_blocking_api_or_video(db_path, tmp_path):
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    html = "<!doctype html><html><body><div id='root'>Dexservatorio</div></body></html>"
    (dist / "index.html").write_text(html, encoding="utf-8")
    (assets / "app.js").write_text("console.log('ok')", encoding="utf-8")

    pipeline = FakePipeline([bird(SWAN, 0.9)], jpeg=small_jpeg(), jpeg_id=1)
    client = client_for(pipeline, db_path, dist_dir=dist)

    root_response = client.get("/")
    assert root_response.status_code == 200
    assert "Dexservatorio" in root_response.text

    asset_response = client.get("/assets/app.js")
    assert asset_response.status_code == 200
    assert "console.log('ok')" in asset_response.text

    api_response = client.get("/api/aves")
    assert api_response.status_code == 200
    assert api_response.json()["aves"][0]["codigo_clase"] == SWAN

    app = create_app(pipeline, db_path=db_path, dist_dir=dist)
    endpoint = next(route.endpoint for route in app.routes if route.path == "/video")

    async def check_video():
        response = await endpoint()
        first = await response.body_iterator.__anext__()
        await response.body_iterator.aclose()
        return first

    assert asyncio.run(check_video()).startswith(f"--{BOUNDARY}\r\n".encode())


def test_missing_dist_returns_clear_build_message_and_keeps_api_and_video(db_path, tmp_path):
    missing_dist = tmp_path / "sin_compilar"
    pipeline = FakePipeline([bird(SWAN, 0.88)], jpeg=small_jpeg(), jpeg_id=1)
    client = client_for(pipeline, db_path, dist_dir=missing_dist)

    root_response = client.get("/")
    assert root_response.status_code == 503
    assert "npm run build" in root_response.text

    api_response = client.get("/api/aves")
    assert api_response.status_code == 200
    assert api_response.json()["aves"][0]["codigo_clase"] == SWAN

    app = create_app(pipeline, db_path=db_path, dist_dir=missing_dist)
    endpoint = next(route.endpoint for route in app.routes if route.path == "/video")

    async def check_video():
        response = await endpoint()
        first = await response.body_iterator.__anext__()
        await response.body_iterator.aclose()
        return first

    assert asyncio.run(check_video()).startswith(f"--{BOUNDARY}\r\n".encode())


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_automatic_docs_are_disabled_because_they_load_from_the_internet(db_path, path):
    assert client_for(FakePipeline(), db_path).get(path).status_code == 404


def test_pipeline_starts_and_stops_with_the_app(db_path):
    pipeline = FakePipeline()
    with client_for(pipeline, db_path) as client:
        assert pipeline.started and not pipeline.stopped
        client.get("/api/aves")
    assert pipeline.stopped


# --- /video ---

def test_mjpeg_part_format():
    jpeg = small_jpeg()
    part = mjpeg_part(jpeg)
    header = f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpeg)}\r\n\r\n".encode()
    assert part == header + jpeg + b"\r\n"


def test_video_route_declares_the_multipart_stream(db_path):
    app = create_app(FakePipeline(jpeg=small_jpeg(), jpeg_id=1), db_path=db_path)
    endpoint = next(route.endpoint for route in app.routes if route.path == "/video")

    async def check():
        response = await endpoint()
        first = await response.body_iterator.__anext__()
        await response.body_iterator.aclose()
        return response, first

    response, first = asyncio.run(check())
    assert response.media_type == f"multipart/x-mixed-replace; boundary={BOUNDARY}"
    assert response.headers["cache-control"] == "no-store"
    assert first.startswith(f"--{BOUNDARY}\r\n".encode())


def test_stream_sends_each_frame_once_and_new_ones_when_they_arrive():
    jpeg_a, jpeg_b = small_jpeg(50), small_jpeg(200)
    pipeline = FakePipeline(jpeg=jpeg_a, jpeg_id=1)

    async def check():
        stream = mjpeg_stream(pipeline)
        first = await stream.__anext__()
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(stream.__anext__(), 0.2)
        return first, stream

    first, _ = asyncio.run(check())
    assert first == mjpeg_part(jpeg_a)

    async def check_new():
        stream = mjpeg_stream(pipeline)
        await stream.__anext__()
        pipeline.jpeg, pipeline.jpeg_id = jpeg_b, 2
        second = await asyncio.wait_for(stream.__anext__(), 1.0)
        await stream.aclose()
        return second

    assert asyncio.run(check_new()) == mjpeg_part(jpeg_b)


def test_stream_shows_a_no_signal_image_until_the_first_frame_arrives():
    async def check():
        stream = mjpeg_stream(FakePipeline())
        part = await stream.__anext__()
        await stream.aclose()
        return part

    part = asyncio.run(check())
    assert part == mjpeg_part(no_signal_jpeg())
    image = cv2.imdecode(np.frombuffer(no_signal_jpeg(), dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image.shape[2] == 3 and image.std() > 1


# --- las transmisiones esperan avisos y no preguntan cada pocos milisegundos ---

def test_the_video_stream_wakes_up_when_the_pipeline_notifies(monkeypatch):
    monkeypatch.setattr(app_module, "STREAM_SAFETY_SECONDS", 30.0)
    jpeg_a, jpeg_b = small_jpeg(50), small_jpeg(200)
    pipeline = FakePipeline(jpeg=jpeg_a, jpeg_id=1)

    async def check():
        stream = mjpeg_stream(pipeline)
        await stream.__anext__()
        waiting = asyncio.ensure_future(stream.__anext__())
        await asyncio.sleep(0.3)
        still_waiting = not waiting.done()
        pipeline.jpeg, pipeline.jpeg_id = jpeg_b, 2
        started = asyncio.get_running_loop().time()
        await asyncio.get_running_loop().run_in_executor(None, pipeline.notify)
        second = await asyncio.wait_for(waiting, 2.0)
        elapsed = asyncio.get_running_loop().time() - started
        await stream.aclose()
        return still_waiting, second, elapsed

    still_waiting, second, elapsed = asyncio.run(check())
    assert still_waiting and second == mjpeg_part(jpeg_b) and elapsed < 0.5


def test_the_tracking_stream_wakes_up_when_the_pipeline_notifies(monkeypatch):
    monkeypatch.setattr(app_module, "STREAM_SAFETY_SECONDS", 30.0)
    pipeline = FakePipeline()
    pipeline.tracking_data = tracking_state(1)

    async def check():
        stream = tracking_stream(pipeline)
        await stream.__anext__()
        waiting = asyncio.ensure_future(stream.__anext__())
        await asyncio.sleep(0.3)
        still_waiting = not waiting.done()
        pipeline.tracking_data = tracking_state(2)
        await asyncio.get_running_loop().run_in_executor(None, pipeline.notify)
        second = await asyncio.wait_for(waiting, 2.0)
        await stream.aclose()
        return still_waiting, second

    still_waiting, second = asyncio.run(check())
    assert still_waiting and parse_event(second)["secuencia"] == 2


def test_the_streams_stop_listening_when_the_client_leaves():
    pipeline = FakePipeline(jpeg=small_jpeg(), jpeg_id=1)

    async def check():
        video, tracking = mjpeg_stream(pipeline), tracking_stream(pipeline)
        await video.__anext__()
        await tracking.__anext__()
        during = len(pipeline.subscribers)
        await video.aclose()
        await tracking.aclose()
        return during, len(pipeline.subscribers)

    assert asyncio.run(check()) == (2, 0)


def test_a_notification_after_the_loop_closed_does_not_fail():
    pipeline = FakePipeline(jpeg=small_jpeg(), jpeg_id=1)
    # el lazo se cierra a mano, sin cerrar el generador, asi el aviso sigue suscrito como en un cierre brusco
    # con asyncio.run el generador se cerraba al final y el aviso ya no llegaba a nadie
    loop = asyncio.new_event_loop()
    stream = mjpeg_stream(pipeline)
    first = loop.run_until_complete(stream.__anext__())
    loop.close()
    assert first == mjpeg_part(pipeline.jpeg)
    assert len(pipeline.subscribers) == 1
    pipeline.notify()  # el lazo ya se cerró: el aviso se ignora sin romper nada
    assert len(pipeline.subscribers) == 1


# --- /api/seguimiento (canal SSE) ---

TRACK = {"id": 3, "estado": "analizando", "edad": 0.53, "visible": True, "bbox": [10, 20, 110, 80]}


def tracking_state(sequence=1, tracks=(TRACK,)):
    return {"secuencia": sequence, "ancho": 1280, "alto": 720, "pistas": list(tracks)}


def parse_event(event):
    text = event.decode("utf-8")
    assert text.startswith("data: ") and text.endswith("\n\n")
    return json.loads(text[len("data: "):-2])


def test_sse_event_format_is_one_json_line_ended_by_a_blank_line():
    event = sse_event(tracking_state())
    assert event.endswith(b"\n\n") and event.count(b"\n") == 2
    assert parse_event(event) == tracking_state()


def test_the_tracking_stream_sends_the_current_state_right_away():
    pipeline = FakePipeline()
    pipeline.tracking_data = tracking_state(5)

    async def check():
        stream = tracking_stream(pipeline)
        first = await stream.__anext__()
        await stream.aclose()
        return first

    assert parse_event(asyncio.run(check()))["secuencia"] == 5


def test_the_tracking_stream_sends_each_state_once_and_new_ones_when_they_arrive():
    pipeline = FakePipeline()
    pipeline.tracking_data = tracking_state(1)

    async def check():
        stream = tracking_stream(pipeline)
        await stream.__anext__()
        waiting = asyncio.ensure_future(stream.__anext__())
        await asyncio.sleep(0.2)
        still_waiting = not waiting.done()
        pipeline.tracking_data = tracking_state(2, [])
        second = await asyncio.wait_for(waiting, 1.0)
        await stream.aclose()
        return still_waiting, second

    still_waiting, second = asyncio.run(check())
    assert still_waiting
    assert parse_event(second) == tracking_state(2, [])


def test_a_comment_keeps_the_tracking_connection_alive_when_nothing_changes(monkeypatch):
    monkeypatch.setattr(app_module, "TRACKING_KEEPALIVE_SECONDS", 0.05)

    async def check():
        stream = tracking_stream(FakePipeline())
        await stream.__anext__()
        keepalive = await asyncio.wait_for(stream.__anext__(), 1.0)
        await stream.aclose()
        return keepalive

    assert asyncio.run(check()) == b": keepalive\n\n"


def test_the_tracking_route_declares_an_event_stream_that_is_not_cached(db_path):
    app = create_app(FakePipeline(), db_path=db_path)
    endpoint = next(route.endpoint for route in app.routes if route.path == "/api/seguimiento")

    async def check():
        response = await endpoint()
        first = await response.body_iterator.__anext__()
        await response.body_iterator.aclose()
        return response, first

    response, first = asyncio.run(check())
    assert response.media_type == "text/event-stream"
    assert response.headers["cache-control"] == "no-store"
    assert parse_event(first)["pistas"] == []


def test_the_tracking_route_only_accepts_reads(db_path):
    assert client_for(FakePipeline(), db_path).post("/api/seguimiento").status_code == 405


def test_json_gives_the_real_rotation_seconds_in_use(db_path, monkeypatch):
    monkeypatch.setattr(settings, "ROTATION_SECONDS", 10)
    response = client_for(FakePipeline([]), db_path).get("/api/aves")
    assert response.json()["rotation_seconds"] == 10
