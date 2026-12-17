# Estructura del repositorio

Árbol real después de la interfaz web y los scripts de arranque.

```
dexservatorio/
  .gitattributes
  .gitignore
  README.md
  requirements.txt
  requirements-jetson.txt          (dependencias para NVIDIA Jetson, ARM64 con Python 3.10)
  requirements-jetson-exportar.txt (solo para exportar el modelo a TensorRT en el Jetson)
  instalar_requisitos.bat       (instala el entorno, elige solo GPU o CPU)
  instalar_requisitos_cpu.bat   (atajo que instala la versión CPU)
  instalar_requisitos_linux.sh  (instala el entorno en un PC con Linux x86_64, solo CPU)
  iniciar_demo.bat              (demostración con demo_aves_v2.mp4)
  iniciar_red.bat               (la misma demostración visible desde un teléfono)
  detener_demo.bat              (cierra todo)
  limpiar_demo.bat              (muestra y borra, con confirmación, lo que el programa deja fuera de su carpeta)
  iniciar_jetson.sh             (forma principal en el Jetson, con Docker y la GPU)
  diagnostico_jetson.sh         (resumen del Jetson en un bloque, se corre primero)
  instalar_requisitos_jetson.sh, iniciar_demo.sh, iniciar_red.sh, detener_demo.sh   (lo mismo en Linux, por ejemplo en el Jetson)
  .venv/            (entorno virtual, fuera de Git)
  backend/
    arranque.py
    instancia.py        (bloqueo para que corra un solo supervisor a la vez)
    origen_cifrado.py   (origen de la cámara, DPAPI en Windows y archivo privado en Linux)
    plataforma.py       (dice si el equipo es Windows, Linux o un Jetson)
    procesos.py
    api/
      admin.py          (rutas del panel de administración de fichas, solo desde este equipo)
      app.py
      estadisticas.py   (rutas de la página de estadísticas, solo desde este equipo)
      fuente.py
      imagen.py
    captura/
      fuente_video.py
      lector.py
      origen.py
    db/
      avistamientos.py
      connection.py
      especies.py
      estadisticas.py   (consultas de solo lectura, resumen y CSV)
      schema.sql
      semilla.py
    inferencia/
      detector.py
      dispositivo.py
      entorno.py
      modelo.py         (elige el modelo .pt o el motor de TensorRT)
      pipeline.py
      seguimiento.py
  config/
    settings.py
  data/
    semilla_especies.json
    clases_modelo.json
    ajustes_ultralytics/   (ajustes locales de Ultralytics, fuera de Git)
    dexservatorio.db       (base local, fuera de Git)
    dataset/        (el contenido no va a Git)
    videos/         (videos de prueba como demo_aves_v2.mp4 y sus créditos, fuera de Git)
  docker/
    Dockerfile.jetson        (imagen del programa sobre la oficial de Ultralytics para JetPack 6)
    requirements-docker.txt  (lo que esa imagen no trae para el servidor web)
  docs/
    decisiones.md
    estructura.md
    frontend.md
    instalacion.md
    jetson.md           (llevar el programa a un NVIDIA Jetson)
    plan_seguimiento.md
  frontend/
    index.html
    estadisticas.html   (página de estadísticas, aparte de la del visitante)
    package.json
    package-lock.json
    vite.config.js
    src/            (componentes React, rotación de fichas y recuadro de seguimiento)
      admin/        (formulario del panel de administración de fichas)
      estadisticas/ (tarjetas, gráficos SVG y tabla de la página de estadísticas)
    node_modules/   (fuera de Git)
    dist/           (interfaz compilada, fuera de Git)
  models/
    modelo_aves_humedal.pt   (copia del modelo, fuera de Git)
    modelo_aves_humedal.engine (motor de TensorRT, se crea en el Jetson, fuera de Git)
  scripts/
    cargar_semilla.py
    configurar_origen.py
    copiar_modelo.py
    empaquetar.bat
    empaquetar_linux.py   (paquete para Linux sin .venv, carpeta y .tar.gz)
    exportar_clases_modelo.py
    exportar_tensorrt.py  (exporta el modelo a TensorRT en el Jetson)
    iniciar_servidor.py
    instalar_tarea.ps1
    ip_local.py
    limpiar_demo.py       (lógica de limpiar_demo.bat)
    linux/                (servicios de systemd de ejemplo y su instalador manual)
    medir_fps.py          (mide los cuadros por segundo de la detección)
    navegador_quiosco.py
    preparar_instalacion.py (decide GPU o CPU y revisa internet y .venv antes de instalar)
    quitar_tarea.ps1
    revisar_arranque.py   (puerto ocupado y causa de una falla, para iniciar_demo)
    revisar_python.py     (revisa la version de Python antes de todo)
    supervisor.py
```

Las pruebas (pytest y Vitest), los instaladores y arranques anteriores y los restos de desarrollo se movieron a una carpeta de respaldo fuera del repositorio. Ver "Limpieza para la demostración" en decisiones.md.

## Qué contiene cada carpeta
- backend/ código del servidor. arranque.py tiene las revisiones previas al inicio, origen_cifrado.py el cifrado DPAPI del origen del video y procesos.py los logs sin direcciones y el cierre de procesos. Dentro:
  - api/ aplicación FastAPI (video MJPEG, canal SSE de seguimiento, JSON de aves e interfaz compilada con su caché), fuente de las etiquetas y dibujo de recuadros (solo en depuración), miniaturas y JPEG en memoria.
  - captura/ origen del video, reintento y lectura del último cuadro.
  - db/ esquema SQLite, conexión, semilla, fichas de especies y registro de avistamientos.
  - inferencia/ carga segura de Ultralytics, elección de dispositivo, detector, seguimiento de aves (seguimiento.py: pistas por posición, confirmación a los 2 s y una entrada por especie) y pipeline, que publica el video, las aves confirmadas y las pistas, y avisa a las transmisiones en cada cuadro.
- config/ archivo único de configuración con las constantes del proyecto.
- data/ semilla de especies, clases del modelo, base de datos local, dataset y videos de prueba. Lo pesado y lo local queda fuera de Git.
- docs/ documentación del proyecto.
- frontend/ interfaz web en React generada con Vite. Se compila con `npm run build` y el resultado queda en `frontend/dist`, que FastAPI entrega en la raíz del mismo servidor. Dentro de `src/`: `recuadro.js` (lógica del recuadro de seguimiento), `TrackingBox.jsx` (capa SVG sobre el video), `carousel.js` (rotación de fichas), `BirdModal.jsx` (ficha), `ficha.js` (conteo del porcentaje y variables de su animación), `escritura.js` (orden, tiempos y velocidad de la escritura de la ficha), `TypeText.jsx` (texto que se escribe letra por letra con CSS), `secuencia.js` y `ConfirmationEffects.jsx` (destello y trazo viajero al confirmarse un ave), `tiempo.js` (factor de cámara lenta con `?lento=4`) y `demoData.js` (modo demostración).
- models/ modelo de visión artificial entrenado (archivo .pt). No se sube a Git.
- Raíz: los 6 .bat de uso diario, que se abren con doble clic desde la carpeta del programa: `instalar_requisitos.bat` (entorno y paquetes, elige solo GPU o CPU), `instalar_requisitos_cpu.bat` (atajo para la versión CPU), `iniciar_demo.bat` y `detener_demo.bat` (demostración con demo_aves_v2.mp4), `iniciar_red.bat` (la misma demostración visible desde un teléfono en la red local) y `limpiar_demo.bat` (borra, con confirmación, lo que el programa deja fuera de su carpeta).
- scripts/ utilidades de uso interno. Los .py se ejecutan con `python -m scripts.nombre` desde la raíz. `empaquetar.bat` genera una carpeta lista para otro PC, con los .bat en su raíz y sin los scripts de la instalación final (`instalar_tarea.ps1` y `quitar_tarea.ps1`).

## Arranque
- Demostración: `iniciar_demo.bat` abre la interfaz en el navegador con `data\videos\demo_aves_v2.mp4` y 10 s por ficha. Se cierra con `detener_demo.bat`.
- Con otro origen de video: definir `DEXSERVATORIO_VIDEO_SOURCE` y ejecutar `python -m scripts.iniciar_servidor`, con la interfaz ya compilada en `frontend/dist`.

FastAPI entrega la interfaz en `/`, el video en `/video`, las pistas de seguimiento por SSE en `/api/seguimiento` y las fichas en `/api/aves`, todo desde `127.0.0.1`. La página de estadísticas va en `/estadisticas`, con sus datos en `/api/estadisticas` y `/api/estadisticas.csv`, y solo responde desde el mismo equipo salvo que se definan `DEXSERVATORIO_ESTADISTICAS_RED` y `DEXSERVATORIO_RED`. Variables opcionales: `DEXSERVATORIO_BD` (otra ruta para la base de avistamientos), `DEXSERVATORIO_DEPURAR_CUADROS` (dibuja los cuadrados en el video) y `DEXSERVATORIO_RED` (el servidor escucha en la red local, solo la activa `iniciar_red.bat`). Si falta compilar la interfaz, `/` responde un aviso y la API y el video siguen funcionando.

## Pendientes
- El modelo original (modelo_aves_humedal.pt) está fuera del repositorio y queda intacto. Falta decidir qué se hace con él. Mientras tanto, se trabaja con una copia en models/.
