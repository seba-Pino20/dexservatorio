CREATE TABLE IF NOT EXISTS especie (
    id_especie INTEGER PRIMARY KEY,
    codigo_clase VARCHAR NOT NULL UNIQUE,
    nombre_comun VARCHAR NOT NULL,
    nombre_cientifico VARCHAR NOT NULL,
    familia VARCHAR NOT NULL,
    estado_conservacion VARCHAR NOT NULL,
    alimentacion VARCHAR NOT NULL,
    habitat TEXT NOT NULL,
    descripcion TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS avistamiento_log (
    id_avistamiento INTEGER PRIMARY KEY,
    id_especie INTEGER NOT NULL REFERENCES especie (id_especie),
    porcentaje_conf REAL NOT NULL CHECK (porcentaje_conf BETWEEN 0 AND 1),
    fecha_hora DATETIME NOT NULL
);

-- Ayuda a buscar el último avistamiento de una especie para la ventana de 5 minutos
CREATE INDEX IF NOT EXISTS idx_avistamiento_especie_fecha
    ON avistamiento_log (id_especie, fecha_hora);
