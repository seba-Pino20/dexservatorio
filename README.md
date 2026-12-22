# Dexservatorio

Proyecto de título de Ingeniería en Informática (INACAP). Sistema interactivo de visión artificial para el Centro de Visitantes Angostura. Analiza el video de un humedal, reconoce 6 especies de aves y muestra una ficha educativa en una pantalla grande sin botones, para que cualquier visitante aprenda con solo mirar.

Especies que reconoce el modelo: cisne de cuello negro, tagua común, queltehue, loica, martín pescador y chucao.

## Estado
- Backend (FastAPI, Python): captura de video desde archivo, URL http(s) o rtsp, detección con el modelo, seguimiento de aves con confirmación a los 2 s, registro de avistamientos en SQLite, video MJPEG y un canal de seguimiento (SSE) para dibujar los anillos.
- Interfaz web (React con Vite) en `frontend/`: video a pantalla completa con un recuadro que sigue al ave y una ficha educativa. Con una sola ave la ficha queda fija, y con 2 o más aves salen de a una en el modo desfile, unos 6,8 s cada ficha, y la vuelta se repite mientras sigan varias a la vista.
- Scripts de instalación, demostración y empaquetado para Windows en `scripts/`.
- Pendiente: arranque automático al encender Windows con navegador en modo quiosco, medición de rendimiento y manual de operación.

## Instalación
Requisitos: Windows 11 y Python 3.12. No hace falta Node.js ni Git, porque la interfaz viene compilada. Desde la carpeta del programa:

```
instalar_requisitos.bat
```

Crea el entorno virtual e instala lo necesario para ejecutar. Elige solo la versión de PyTorch: para GPU si `nvidia-smi` muestra un controlador NVIDIA que admite la versión de CUDA que se necesita, y para CPU si no, diciendo por qué en una línea. `instalar_requisitos_cpu.bat` instala la versión CPU aunque haya GPU. El modelo `modelo_aves_humedal.pt` va dentro de `models\` y el video de demostración `demo_aves_desfile.mp4` (con sus créditos en `CREDITOS.md`) dentro de `data\videos\`. El detalle está en [docs/instalacion.md](docs/instalacion.md).

## Uso
- `iniciar_demo.bat` abre la interfaz en el navegador con `data\videos\demo_aves_desfile.mp4`. Se cierra con `detener_demo.bat`.
- `iniciar_red.bat` hace lo mismo y muestra una dirección para abrirla desde un teléfono en la misma red. Expone el video y la API a la red local sin contraseña, así que se usa solo en una red de confianza.
- `limpiar_demo.bat` muestra lo que el programa dejó fuera de su carpeta (carpeta de datos, temporales y cachés) y lo borra solo si se confirma.
- Con otro origen de video (archivo, URL http(s) o rtsp): se define la variable de entorno `DEXSERVATORIO_VIDEO_SOURCE` y se ejecuta `.venv\Scripts\python.exe -m scripts.iniciar_servidor`. El origen no se guarda en archivos del proyecto.
- `http://127.0.0.1:8000/estadisticas` muestra los avistamientos registrados con gráficos, una tabla y descarga en CSV. Es para el personal, solo lee la base y por defecto solo se abre desde el mismo equipo.
- `http://127.0.0.1:8000/admin` permite al personal editar los textos de la ficha de las 6 especies. Solo se abre desde el mismo equipo y no agrega ni borra especies.
- La base de avistamientos y la semilla se respaldan solas, al iniciar el programa, después de cada guardado en `/admin`, cada 6 horas mientras corre si la base cambió, y al cerrarlo con `detener_demo.bat` si la base cambió. Las copias quedan en `%LOCALAPPDATA%\Dexservatorio\respaldos` y, si se configura, también en un NAS. Cómo configurarlo y cómo restaurar está en [docs/recuperacion.md](docs/recuperacion.md).
- La interfaz queda en `http://127.0.0.1:8000/`, el video en `/video`, el seguimiento en `/api/seguimiento` y las fichas en `/api/aves`. Por defecto el servidor escucha solo en la dirección local.

## Archivos de cada paquete
- Paquete de Windows: los `.bat` de la raíz, `instalar_requisitos.bat`, `instalar_requisitos_cpu.bat`, `iniciar_demo.bat`, `iniciar_red.bat`, `detener_demo.bat` y `limpiar_demo.bat`.
- Los scripts para generar los paquetes y las pruebas son del repositorio y no viajan en los paquetes.

## Modelo y video de demostración
El modelo entrenado y el video de demostración ya vienen incluidos en el repositorio:
- `models/modelo_aves_humedal.pt`, el modelo que reconoce las 6 especies.
- `data/videos/demo_aves_desfile.mp4`, el video que usa `iniciar_demo.bat`.

Los créditos y las licencias del material del video están en `data/videos/CREDITOS.md`.

## Pruebas
Las pruebas de Windows están en el repositorio: las de Python en `tests/` y las de la interfaz junto a su código, en `frontend/src/` (archivos `*.test.js`). Ninguna escribe en archivos del repositorio. Las que usan la base o la semilla trabajan sobre copias en una carpeta temporal.

```
.venv\Scripts\python.exe -m pip install --no-deps -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

Para la interfaz hace falta Node.js. Dentro de `frontend/`:

```
npm install
npm test
npm run lint
```

Para comprobar que el análisis no usa internet ni guarda imágenes se ejecuta `.venv\Scripts\python.exe -m scripts.verificar_sin_red`. El detalle está en `docs/instalacion.md`.

## Documentación
- [docs/instalacion.md](docs/instalacion.md) instalación y comandos.
- [docs/frontend.md](docs/frontend.md) interfaz web: anillos, caché, compilación y desarrollo.
- [docs/estructura.md](docs/estructura.md) árbol de carpetas y qué contiene cada una.
- [docs/recuperacion.md](docs/recuperacion.md) respaldos, configuración del NAS y recuperación en otro equipo.
- [docs/decisiones.md](docs/decisiones.md) decisiones y pendientes.

## Autores
- Sebastián Pino
- Benjamín Bravo

Proyecto de Título, INACAP, 2026, para el Centro de Visitantes Angostura de Colbún.

## Licencia
Este proyecto se distribuye bajo la licencia AGPL-3.0. El texto completo está en `LICENSE`.
