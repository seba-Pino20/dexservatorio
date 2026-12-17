# Dexservatorio

Proyecto de título de Ingeniería en Informática (INACAP). Sistema interactivo de visión artificial para el Centro de Visitantes Angostura. Analiza el video de un humedal, reconoce 6 especies de aves y muestra una ficha educativa en una pantalla grande sin botones, para que cualquier visitante aprenda con solo mirar.

Especies que reconoce el modelo: cisne de cuello negro, tagua común, queltehue, loica, martín pescador y chucao.

## Estado
- Backend (FastAPI, Python): captura de video desde archivo, URL http(s) o rtsp, detección con el modelo, seguimiento de aves con confirmación a los 2 s, registro de avistamientos en SQLite, video MJPEG y un canal de seguimiento (SSE) para dibujar los anillos.
- Interfaz web (React con Vite) en `frontend/`: video a pantalla completa con dos anillos que siguen a cada ave y ficha educativa que rota sola.
- Scripts de instalación, demostración y empaquetado para Windows en `scripts/`, y sus equivalentes para Linux: NVIDIA Jetson, preparados pero sin probar en un Jetson real, y un PC x86_64 solo con CPU con `instalar_requisitos_linux.sh`, sin probar todavía en un Linux real.
- Pendiente: arranque automático al encender Windows con navegador en modo quiosco, medición de rendimiento y manual de operación.

## Instalación
Requisitos: Windows 11 y Python 3.12. No hace falta Node.js ni Git, porque la interfaz viene compilada. Desde la carpeta del programa:

```
instalar_requisitos.bat
```

Crea el entorno virtual e instala lo necesario para ejecutar. Elige solo la versión de PyTorch: para GPU si `nvidia-smi` muestra un controlador NVIDIA que admite la versión de CUDA que se necesita, y para CPU si no, diciendo por qué en una línea. `instalar_requisitos_cpu.bat` instala la versión CPU aunque haya GPU. El modelo `modelo_aves_humedal.pt` va dentro de `models\` y el video de demostración `demo_aves_v2.mp4` (con sus créditos en `CREDITOS.md`) dentro de `data\videos\`. El detalle está en [docs/instalacion.md](docs/instalacion.md).

## Uso
- `iniciar_demo.bat` abre la interfaz en el navegador con `data\videos\demo_aves_v2.mp4` y 10 s por ficha. Se cierra con `detener_demo.bat`.
- `iniciar_red.bat` hace lo mismo y muestra una dirección para abrirla desde un teléfono en la misma red. Expone el video y la API a la red local sin contraseña, así que se usa solo en una red de confianza.
- `limpiar_demo.bat` muestra lo que el programa dejó fuera de su carpeta (carpeta de datos, temporales y cachés) y lo borra solo si se confirma.
- Con otro origen de video (archivo, URL http(s) o rtsp): se define la variable de entorno `DEXSERVATORIO_VIDEO_SOURCE` y se ejecuta `.venv\Scripts\python.exe -m scripts.iniciar_servidor`. El origen no se guarda en archivos del proyecto.
- `http://127.0.0.1:8000/estadisticas` muestra los avistamientos registrados con gráficos, una tabla y descarga en CSV. Es para el personal, solo lee la base y por defecto solo se abre desde el mismo equipo.
- `http://127.0.0.1:8000/admin` permite al personal editar los textos de la ficha de las 6 especies. Solo se abre desde el mismo equipo y no agrega ni borra especies.
- La interfaz queda en `http://127.0.0.1:8000/`, el video en `/video`, el seguimiento en `/api/seguimiento` y las fichas en `/api/aves`. Por defecto el servidor escucha solo en la dirección local.

## Archivos de cada paquete
- Paquete de Windows: los `.bat` de la raíz, `instalar_requisitos.bat`, `instalar_requisitos_cpu.bat`, `iniciar_demo.bat`, `iniciar_red.bat`, `detener_demo.bat` y `limpiar_demo.bat`. No trae los `.sh`.
- Paquete de Linux (carpeta y `.tar.gz`): los `.sh` de la raíz, `instalar_requisitos_linux.sh` (PC x86_64, solo CPU), `instalar_requisitos_jetson.sh`, `iniciar_jetson.sh`, `diagnostico_jetson.sh`, `iniciar_demo.sh`, `iniciar_red.sh` y `detener_demo.sh`. No trae los `.bat`, lo que este README dice de un `.bat` vale para su `.sh` del mismo nombre (ver "Linux en un PC" en `docs/instalacion.md` y `docs/jetson.md`).
- Los scripts para generar los paquetes y las pruebas son del repositorio y no viajan en los paquetes.

## Documentación
- [docs/instalacion.md](docs/instalacion.md) instalación y comandos.
- [docs/frontend.md](docs/frontend.md) interfaz web: anillos, caché, compilación y desarrollo.
- [docs/estructura.md](docs/estructura.md) árbol de carpetas y qué contiene cada una.
- [docs/jetson.md](docs/jetson.md) cómo llevar el programa a un NVIDIA Jetson (Linux ARM64): scripts `.sh`, dependencias, TensorRT, arranque con systemd y lo que falta probar allá.
- [docs/decisiones.md](docs/decisiones.md) decisiones y pendientes.

## Autores
- Sebastián Pino
- Benjamín Bravo

Proyecto de Título, INACAP, 2026, para el Centro de Visitantes Angostura de Colbún.
