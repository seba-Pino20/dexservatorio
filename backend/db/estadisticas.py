import csv
import io
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import settings

# lectura de los avistamientos para la pagina de estadisticas, solo lectura, aqui no hay ninguna escritura
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
CSV_HEADER = ("Especie", "Nombre científico", "Fecha", "Hora", "Confianza (%)")

ROWS_SQL = (
    "SELECT a.id_avistamiento, a.fecha_hora, a.porcentaje_conf, e.codigo_clase, e.nombre_comun, e.nombre_cientifico "
    "FROM avistamiento_log a JOIN especie e ON e.id_especie = a.id_especie "
    "ORDER BY a.fecha_hora DESC, a.id_avistamiento DESC"
)
SPECIES_SQL = "SELECT codigo_clase, nombre_comun FROM especie ORDER BY id_especie"


def connect_read_only(db_path):
    # mode=ro hace que sqlite rechace cualquier escritura, y query_only lo refuerza en esta conexion
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=settings.DB_BUSY_TIMEOUT_SECONDS)
    conn.execute("PRAGMA query_only = ON")
    conn.row_factory = sqlite3.Row
    return conn


def to_local(text, tz=None):
    # la base guarda la hora en utc, la pagina y el csv la muestran en la hora local del equipo
    moment = datetime.strptime(text, TIME_FORMAT).replace(tzinfo=timezone.utc)
    return moment.astimezone(tz)


def date_text(moment):
    return moment.strftime("%d-%m-%Y")


def time_text(moment):
    return moment.strftime("%H:%M:%S")


def utc_offset_text(moment):
    # por ejemplo utc-03:00, sin el nombre de la zona, que en windows sale en el idioma del sistema
    offset = moment.utcoffset() or timedelta(0)
    minutes = int(offset.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    minutes = abs(minutes)
    return f"UTC{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def read_rows(conn, tz=None):
    rows = []
    for row in conn.execute(ROWS_SQL):
        rows.append({
            "codigo_clase": row["codigo_clase"],
            "nombre_comun": row["nombre_comun"],
            "nombre_cientifico": row["nombre_cientifico"],
            "confianza": float(row["porcentaje_conf"]),
            "momento": to_local(row["fecha_hora"], tz),
        })
    return rows


def summarize(conn, now=None, tz=None, days=settings.STATS_DAYS, recent=settings.STATS_RECENT_LIMIT):
    # todo lo que muestra la pagina, contado a partir de la base, los dias y las horas en hora local
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    species = [(row["codigo_clase"], row["nombre_comun"]) for row in conn.execute(SPECIES_SQL)]
    rows = read_rows(conn, tz)

    per_species = {code: 0 for code, _ in species}
    per_hour = [0] * 24
    per_day = {}
    for row in rows:
        per_species[row["codigo_clase"]] = per_species.get(row["codigo_clase"], 0) + 1
        per_hour[row["momento"].hour] += 1
        day = row["momento"].date()
        per_day[day] = per_day.get(day, 0) + 1

    names = dict(species)
    by_species = [{"codigo_clase": code, "nombre": name, "cantidad": per_species[code]} for code, name in species]
    most_seen = None
    if rows:
        # a igual cantidad gana la que va primero en la tabla especie
        best = max(by_species, key=lambda item: item["cantidad"])
        most_seen = {"nombre": best["nombre"], "cantidad": best["cantidad"]}

    # los ultimos dias, del mas antiguo a hoy, con cero en los dias sin avistamientos
    today = now.date()
    days_list = []
    for back in range(days - 1, -1, -1):
        day = today - timedelta(days=back)
        days_list.append({"fecha": day.isoformat(), "etiqueta": day.strftime("%d-%m"), "cantidad": per_day.get(day, 0)})

    last = None
    if rows:
        first = rows[0]
        last = {"especie": first["nombre_comun"], "fecha": date_text(first["momento"]),
                "hora": time_text(first["momento"])}

    return {
        "total": len(rows),
        "especies_distintas": sum(1 for count in per_species.values() if count),
        "especies_en_catalogo": len(species),
        "mas_vista": most_seen,
        "ultimo": last,
        "por_especie": by_species,
        "por_hora": [{"hora": hour, "cantidad": count} for hour, count in enumerate(per_hour)],
        "por_dia": days_list,
        "ultimos": [
            {"especie": names.get(row["codigo_clase"], row["nombre_comun"]), "fecha": date_text(row["momento"]),
             "hora": time_text(row["momento"])}
            for row in rows[:recent]
        ],
        "zona_horaria": utc_offset_text(now),
        "generado": f"{date_text(now)} {time_text(now)}",
    }


def build_csv(conn, tz=None):
    # para excel en espanol, separador punto y coma, coma decimal, utf-8 con bom y fechas legibles
    rows = read_rows(conn, tz)
    rows.reverse()
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for row in rows:
        confidence = f"{row['confianza'] * 100:.1f}".replace(".", ",")
        writer.writerow((row["nombre_comun"], row["nombre_cientifico"], date_text(row["momento"]),
                         time_text(row["momento"]), confidence))
    return buffer.getvalue().encode("utf-8-sig")


def csv_filename(now=None, tz=None):
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    return f"avistamientos_{now.strftime('%Y-%m-%d')}.csv"
