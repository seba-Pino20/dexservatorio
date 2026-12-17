from backend.db.connection import connect, create_tables
from backend.db.semilla import load_species
from config import settings


# crea las tablas si faltan y carga las especies de la semilla, repetirlo no duplica nada
def main():
    settings.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(settings.DB_PATH)
    create_tables(conn)
    total = load_species(conn, settings.SEED_PATH)
    conn.close()
    print(f"Especies cargadas: {total}")


if __name__ == "__main__":
    main()
