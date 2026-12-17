import os
from urllib.parse import urlsplit

from config import settings

SECRET_QUERY_KEYS = ("password", "pass", "pwd", "token", "key")


class VideoSourceNotConfigured(Exception):
    pass


# tipo de origen, rtsp, http o archivo
def source_type(source):
    text = str(source).strip().lower()
    if text.startswith("rtsp://"):
        return "rtsp"
    if text.startswith(("http://", "https://")):
        return "http"
    return "file"


def mask_source(source):
    # la clave nunca debe quedar en logs ni mensajes de error
    text = str(source)
    if source_type(text) == "file":
        return text
    try:
        parts = urlsplit(text)
    except ValueError:
        return "<url no válida>"

    netloc = parts.netloc
    userinfo, at, host = netloc.rpartition("@")
    if at and ":" in userinfo:
        netloc = f"{userinfo.split(':', 1)[0]}:****@{host}"

    pairs = []
    for pair in parts.query.split("&") if parts.query else []:
        key = pair.partition("=")[0]
        pairs.append(f"{key}=****" if key.lower() in SECRET_QUERY_KEYS else pair)
    return parts._replace(netloc=netloc, query="&".join(pairs)).geturl()


# el origen del video sale de la variable de entorno, sin ella el programa no arranca
def get_video_source(environ=os.environ):
    value = environ.get(settings.VIDEO_SOURCE_ENV, "").strip()
    if not value:
        raise VideoSourceNotConfigured(
            f"Falta la variable de entorno {settings.VIDEO_SOURCE_ENV} con el origen del video"
        )
    return value
