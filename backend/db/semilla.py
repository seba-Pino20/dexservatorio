import json
import os
from pathlib import Path

FIELDS = (
    "codigo_clase", "nombre_comun", "nombre_cientifico", "familia",
    "estado_conservacion", "alimentacion", "habitat", "descripcion",
)

# upsert por codigo_clase, asi los id no cambian cuando se repite la carga
UPSERT_SQL = (
    f"INSERT INTO especie ({', '.join(FIELDS)}) "
    f"VALUES ({', '.join(':' + field for field in FIELDS)}) "
    "ON CONFLICT (codigo_clase) DO UPDATE SET "
    + ", ".join(f"{field} = excluded.{field}" for field in FIELDS if field != "codigo_clase")
)


def load_species(conn, json_path):
    species = json.loads(Path(json_path).read_text(encoding="utf-8"))

    # se valida todo antes de insertar para no dejar la carga a medias
    for item in species:
        missing = [field for field in FIELDS if not str(item.get(field, "")).strip()]
        if missing:
            codigo = item.get("codigo_clase", "?")
            raise ValueError(f"A la especie {codigo} le faltan campos: {', '.join(missing)}")

    with conn:
        for item in species:
            conn.execute(UPSERT_SQL, {field: item[field] for field in FIELDS})
    return len(species)


def export_species(conn, json_path):
    # reescribe la semilla desde la base, con el mismo formato, asi un cambio del panel no se pierde
    # se escribe en un archivo aparte y se reemplaza de una vez, nunca queda una semilla a medias
    rows = conn.execute(f"SELECT {', '.join(FIELDS)} FROM especie ORDER BY id_especie")
    species = [{field: row[field] for field in FIELDS} for row in rows]
    path = Path(json_path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes((json.dumps(species, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    os.replace(temporary, path)
    return len(species)
