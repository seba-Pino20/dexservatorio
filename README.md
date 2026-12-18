# Dexservatorio

Proyecto de título de Ingeniería en Informática (INACAP). Sistema interactivo de visión artificial para el Centro de Visitantes Angostura. Analiza el video de un humedal, reconoce 6 especies de aves y muestra una ficha educativa en una pantalla grande sin botones, para que cualquier visitante aprenda con solo mirar.

Especies que reconoce el modelo: cisne de cuello negro, tagua común, queltehue, loica, martín pescador y chucao.

## Estado
- Backend (FastAPI, Python): captura de video desde archivo, URL http(s) o rtsp, detección con el modelo, seguimiento de aves con confirmación a los 2 s, registro de avistamientos en SQLite, video MJPEG y un canal de seguimiento (SSE) para dibujar los anillos.
- Interfaz web (React con Vite) en `frontend/`: el video con un recuadro sobre el ave de la ficha, y una ficha para niños pequeños que rota sola entre las aves a la vista.
- Versión para Windows: se instala con `instalar_requisitos.bat` y se usa con `iniciar_demo.bat` y `detener_demo.bat`.
- Pendiente: arranque automático al encender el equipo, medición de rendimiento y manual de operación.

## Instalación
Requisitos: Windows 11 y Python 3.12. No hace falta Node.js ni Git, porque la interfaz viene compilada. Desde la carpeta del programa:

```
instalar_requisitos.bat
```

Crea el entorno virtual e instala lo necesario para ejecutar. Elige solo la versión de PyTorch: para GPU si `nvidia-smi` muestra un controlador NVIDIA que admite la versión de CUDA que se necesita, y para CPU si no, diciendo por qué en una línea. `instalar_requisitos_cpu.bat` instala la versión CPU aunque haya GPU. El modelo `modelo_aves_humedal.pt` va dentro de `models\` y el video de demostración `demo_aves_v2.mp4` (con sus créditos en `CREDITOS.md`) dentro de `data\videos\`. El detalle está en [docs/instalacion.md](docs/instalacion.md).

## Uso
- `iniciar_demo.bat` abre la interfaz en el navegador con `data\videos\demo_aves_v2.mp4` y 10 s por ficha. Se cierra con `detener_demo.bat`.
- Con la variable `DEXSERVATORIO_DEMO_ESCENA=movimiento`, `iniciar_demo.bat` usa en su lugar `data\videos\demo_aves_movimiento.mp4`, en el que las aves de la escena final recorren la pantalla. Sin la variable se usa la escena de siempre.
- Con otro origen de video (archivo, URL http(s) o rtsp): se define la variable de entorno `DEXSERVATORIO_VIDEO_SOURCE` y se ejecuta `.venv\Scripts\python.exe -m scripts.iniciar_servidor`. El origen no se guarda en archivos del proyecto.
- `http://127.0.0.1:8000/estadisticas` muestra los avistamientos registrados con gráficos, una tabla y descarga en CSV. Es para el personal, solo lee la base y por defecto solo se abre desde el mismo equipo.
- `http://127.0.0.1:8000/admin` permite al personal editar los textos de la ficha de las 6 especies. Solo se abre desde el mismo equipo y no agrega ni borra especies.
- La interfaz queda en `http://127.0.0.1:8000/`, el video en `/video`, el seguimiento en `/api/seguimiento` y las fichas en `/api/aves`. Por defecto el servidor escucha solo en la dirección local.

## Documentación
- [docs/instalacion.md](docs/instalacion.md) instalación y comandos.
- [docs/frontend.md](docs/frontend.md) interfaz web: anillos, caché, compilación y desarrollo.
- [docs/estructura.md](docs/estructura.md) árbol de carpetas y qué contiene cada una.
- [docs/decisiones.md](docs/decisiones.md) decisiones y pendientes.

## Autores
- Sebastián Pino
- Benjamín Bravo

Proyecto de Título, INACAP, 2026, para el Centro de Visitantes Angostura de Colbún.
