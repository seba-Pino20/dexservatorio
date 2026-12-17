# Dexservatorio en NVIDIA Jetson

Notas para llevar el programa a un NVIDIA Jetson (ARM64, JetPack basado en Ubuntu). Se supone JetPack 6 con Python 3.10, porque no se sabe el modelo exacto del equipo. Todo lo de este documento quedó preparado y revisado en Windows, pero no se ejecutó en un Jetson.

## Inventario de lo que depende de Windows o de x86

Revisión del código y los scripts antes de los cambios para Linux.

| Archivo | Qué depende de Windows o de x86 | Qué pasa en Linux sin cambios |
|---|---|---|
| `iniciar_demo.bat`, `iniciar_red.bat`, `detener_demo.bat`, `instalar_requisitos.bat`, `instalar_requisitos_cpu.bat` | Son de `cmd.exe`. Usan `.venv\Scripts\pythonw.exe`, `curl.exe`, `ping -n`, `start ""` y `powershell.exe` para cerrar procesos. | No corren. Hacen falta equivalentes `.sh`. |
| `scripts/empaquetar.bat` | `cmd.exe`, `robocopy` y `.venv\Scripts\python.exe`. | No corre. |
| `scripts/instalar_tarea.ps1`, `scripts/quitar_tarea.ps1` | Programador de tareas de Windows y `pythonw.exe`. | No existe. En Linux el arranque automático se hace con systemd. |
| `scripts/supervisor.py` | En Windows mete al servidor en un grupo de procesos (Job Object) para que muera si el supervisor muere. En otros sistemas no hace nada parecido. | Corre, pero si el supervisor muere a la fuerza (por ejemplo `kill -9`) el servidor puede quedar huérfano ocupando el puerto. |
| `backend/procesos.py` | `KillOnCloseJob` y `CREATE_SUSPENDED` usan `kernel32` con `ctypes`. `kill_tree` usa `psutil`, que sí funciona en Linux. | `KillOnCloseJob` lanza un error fuera de Windows, y el supervisor ya no lo usa allí. El resto funciona. |
| `backend/origen_cifrado.py` | Cifra el origen de la cámara con DPAPI (`crypt32`), que solo existe en Windows. | No se puede guardar ni leer el origen: `configurar_origen` falla y el supervisor no encuentra la cámara guardada. |
| `scripts/configurar_origen.py` | Los textos dicen "para este usuario de Windows". | Funciona igual que `origen_cifrado.py`, o sea, falla. |
| `scripts/navegador_quiosco.py` | Busca `msedge.exe` en las carpetas de Archivos de programa y usa la opción `--edge-kiosk-type`. | No encuentra navegador. En el Jetson se usa Chromium. |
| `scripts/ip_local.py` | Usa la dirección del nombre del equipo. | En Ubuntu el nombre del equipo suele resolver a `127.0.1.1`, que se descarta, y la lista queda vacía. |
| `config/settings.py` | La carpeta de datos del usuario es `%LOCALAPPDATA%\Dexservatorio`. | Sin `LOCALAPPDATA` cae en `data/Dexservatorio` dentro del repositorio, que no es un buen lugar para logs, el origen y el perfil del navegador. |
| `requirements.txt` | `torch==2.14.1+cu126` y `torchvision==0.29.1+cu126` del índice de PyTorch para x86_64 con CUDA 12.6. `nvidia-ml-py` (NVML) no existe en Jetson. Varios paquetes fijados piden Python 3.11 o más nuevo (`numpy` 2.4, `contourpy` 1.3.3, `networkx` 3.6). | La instalación falla en ARM64 con Python 3.10. Hace falta un `requirements-jetson.txt` y el PyTorch de NVIDIA. |
| `backend/inferencia/detector.py` | Ninguna. Usa el `.pt` con PyTorch y elige CUDA si existe. | Funciona, pero sin TensorRT. En un Jetson TensorRT es lo que da los cuadros por segundo. |
| `backend/captura/fuente_video.py` | Abre el video con el backend FFmpeg de OpenCV. | El `opencv-python-headless` de pip trae FFmpeg en ARM64, sin decodificación por hardware. Funciona, con más carga de CPU. |
| `backend/api/app.py` | Acepta rutas con barras invertidas en `assets/`. | Sin efecto en Linux. |
| `backend/api/fuente.py` | Ninguna. La fuente DejaVu Sans viene dentro de `matplotlib`. | Funciona. |
| Codificaciones | El código lee y escribe siempre en UTF-8. Los `.bat` son ASCII con CRLF. El supervisor fija `PYTHONIOENCODING=utf-8`. | Sin problemas. Los `.sh` deben ir con fin de línea LF. |
| Rutas | El código usa `pathlib` y calcula todo desde la raíz del repositorio. | Sin problemas. |
| Python | El proyecto fija Python 3.12. El código no usa nada de 3.11 o posterior (revisado con una búsqueda de las funciones nuevas y con `ast.parse` en modo 3.10). | Debería correr en 3.10, sin probar con un intérprete 3.10 real. |

Lo que se hizo con cada punto está en las secciones siguientes.

## Cómo elige la plataforma el programa
El código elige solo qué hacer según el sistema. En Windows todo sigue igual que antes.

- `backend/plataforma.py` dice si el equipo es Windows, Linux o un Jetson. Un Jetson es Linux con `/etc/nv_tegra_release` o con "Jetson" en `/proc/device-tree/model`. El supervisor escribe la plataforma en su log al arrancar, por ejemplo `Plataforma: jetson aarch64`.
- Carpeta de datos del usuario (logs, origen de la cámara, perfil del navegador): en Windows sigue siendo `%LOCALAPPDATA%\Dexservatorio`. En Linux es `$XDG_DATA_HOME/dexservatorio`, y si esa variable no existe, `~/.local/share/dexservatorio`. `DEXSERVATORIO_DATOS` sigue mandando en los dos.
- Supervisor: en Windows mete al servidor en un grupo de procesos, como antes. En Linux le pide al sistema que mate al servidor si el supervisor muere (`prctl` con `PR_SET_PDEATHSIG`), así no queda un servidor huérfano ocupando el puerto.
- `backend/procesos.py` y `backend/origen_cifrado.py` se pueden importar aunque `ctypes.wintypes` no exista, como pasa en algunas versiones de Python fuera de Windows.
- Navegador del quiosco: Edge en Windows, igual que antes. En Linux busca `chromium-browser`, `chromium`, `google-chrome` o `google-chrome-stable`, en ese orden, y lo abre con `--kiosk`. Si Chromium es el de snap (como en Ubuntu 22.04), su perfil va en `~/snap/chromium/common/dexservatorio-navegador`, porque snap no lo deja escribir en carpetas ocultas de la casa del usuario.
- Direcciones de red (`scripts/ip_local.py`): si el nombre del equipo solo da direcciones locales, en Linux usa `hostname -I`.

## Scripts de Linux
En la raíz hay un `.sh` por cada `.bat` de uso diario. Hacen lo mismo que en Windows, con fin de línea LF (`.gitattributes` lo fija para `*.sh`) y permiso de ejecución en Git.

| Script | Equivale a | Qué hace |
|---|---|---|
| `instalar_requisitos_jetson.sh` | `instalar_requisitos.bat` | Crea `.venv` e instala las dependencias para el Jetson (ver "Dependencias de Python en el Jetson"). |
| `iniciar_demo.sh` | `iniciar_demo.bat` | Arranca el supervisor en segundo plano con `setsid`, con `data/videos/demo_aves_v2.mp4`, `DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO=1` y `DEXSERVATORIO_ROTACION=10`, espera al servidor hasta 90 intentos y abre el navegador con `xdg-open`. Con `DEXSERVATORIO_SIN_NAVEGADOR` no abre el navegador. Igual que el `.bat`, revisa el puerto con `scripts.revisar_arranque` antes de arrancar, y si el servidor no responde muestra la causa del log y cierra el supervisor. |
| `iniciar_red.sh` | `iniciar_red.bat` | Avisa del riesgo, activa `DEXSERVATORIO_RED=1`, llama a `iniciar_demo.sh` y muestra las direcciones que responden. |
| `detener_demo.sh` | `detener_demo.bat` | Termina los procesos `scripts.supervisor` y `scripts.iniciar_servidor` del usuario (primero con `SIGTERM` y a los 15 s a la fuerza) y comprueba que el puerto quede libre. |

- El puerto y la base salen de `config/settings.py`, como en los `.bat`.
- Los scripts no usan `sudo`. Si falta algo del sistema, dicen qué instalar y se detienen.
- Si el programa está instalado como servicio de systemd, se detiene con `systemctl --user stop dexservatorio` y no con `detener_demo.sh`, porque systemd lo vuelve a levantar.

## Dependencias de Python en el Jetson
En el Jetson no sirve `requirements.txt`: fija PyTorch para x86_64 con CUDA 12.6, y varios paquetes en versiones que piden Python 3.11. Por eso hay un `requirements-jetson.txt` aparte.

- Se instala con `pip install --no-deps`, igual que en Windows, para que no entre un segundo paquete de OpenCV (Ultralytics declara `opencv-python` y el proyecto usa solo `opencv-python-headless`).
- Respecto de `requirements.txt` cambian cuatro versiones que piden Python 3.11: `contourpy` 1.3.3 → 1.3.2, `networkx` 3.6.1 → 3.4.2, `numpy` 2.4.6 → 2.2.6 y `starlette` 1.9.0 → 1.7.0. Se agrega `exceptiongroup` 1.3.2, que `anyio` necesita en Python 3.10. Se quitaron `torch` y `torchvision`.
- Cada versión se revisó contra la API de PyPI: todas tienen rueda para Python 3.10 en aarch64 o son de Python puro, y las dependencias declaradas de cada paquete están en la lista con una versión que cumple, salvo `opencv-python` por la razón de arriba. No se instaló en un Jetson real.
- `nvidia-ml-py` se mantiene porque Ultralytics lo declara. En el Jetson no hay NVML y Ultralytics no lo necesita para detectar.

### PyTorch y torchvision
`pip install torch` no sirve en el Jetson: las ruedas de PyPI no traen soporte para la GPU de Jetson. Hay que usar ruedas hechas para la versión de JetPack. `instalar_requisitos_jetson.sh` lee la versión de Jetson Linux en `/etc/nv_tegra_release` y elige:

| Jetson Linux | JetPack | Ruedas por defecto (Python 3.10) |
|---|---|---|
| R36.4 | 6.1 y 6.2 | `torch-2.10.0-cp310-cp310-linux_aarch64.whl` y `torchvision-0.25.0-cp310-cp310-linux_aarch64.whl`, de `https://github.com/ultralytics/assets/releases/download/v0.0.0/`, las que indica la guía de Ultralytics para Jetson con JetPack 6.1 |
| Otra | | El script se detiene y pide definir `TORCH_WHL` y `TORCHVISION_WHL` |

- **Rueda oficial de NVIDIA:** para JetPack 6.1 NVIDIA publica `torch-2.5.0a0+872d972e41.nv24.08.17622132-cp310-cp310-linux_aarch64.whl` en `https://developer.download.nvidia.com/compute/redist/jp/v61/pytorch/`. NVIDIA no publica torchvision ahí: hay que compilar torchvision 0.20 desde el código fuente, que tarda y necesita más paquetes del sistema. Para usarla: `TORCH_WHL=<url de nvidia> TORCHVISION_WHL=<rueda compilada> ./instalar_requisitos_jetson.sh`.
- Los enlaces se comprobaron el 2026-12-07 (responden y tienen el tamaño esperado), sin descargarlos.
- Si el Jetson tiene otro JetPack, la página "PyTorch for Jetson" de NVIDIA y la guía de Ultralytics para Jetson listan las ruedas de cada versión.
- `torch` necesita OpenBLAS del sistema (`sudo apt install libopenblas-dev`). El instalador lo revisa.
- `.venv` se crea con `--system-site-packages`, porque TensorRT para Python viene con JetPack (paquete `python3-libnvinfer`) y no se instala con pip.

## Origen de la cámara en Linux
En Windows el origen (la dirección de la cámara, que puede llevar usuario y clave) se guarda cifrado con DPAPI en `origen.bin`, y eso no cambia. DPAPI no existe en Linux, así que ahí se guarda en un archivo privado:

- Archivo: `origen.txt` en la carpeta de datos del usuario (`~/.local/share/dexservatorio/origen.txt`), fuera del repositorio. Se guarda igual que en Windows: `.venv/bin/python -m scripts.configurar_origen`, que no muestra lo que se escribe.
- El archivo queda con permisos 600 y su carpeta con 700: solo ese usuario los puede leer. Se escribe de una vez con un archivo temporal, para que nunca quede un origen a medias.
- Al leerlo, el programa se niega a usarlo si el archivo es de otro usuario o si otros usuarios lo pueden leer, y dice cómo corregirlo (`chmod 600`). El mensaje nunca muestra el contenido.
- No va cifrado. Lo protegen los permisos del sistema: cualquiera con la cuenta de ese usuario o con `root` lo puede leer. Para el tótem, con la cuenta del quiosco sin acceso de otros, es suficiente.
- Por qué no el llavero del sistema: en Linux el llavero (GNOME Keyring con `secretstorage` o `keyring`) se desbloquea al iniciar sesión con contraseña. Un quiosco que arranca solo, sin que nadie escriba la contraseña, no lo puede abrir. Además habría que instalar paquetes nuevos.
- Sigue sin ir a los logs: el supervisor lo pasa solo al entorno del servidor, como en Windows, y los logs reemplazan cualquier dirección por `<url oculta>`.
- `.gitignore` ignora `origen.bin`, `origen.txt` y `origen.txt.tmp` en cualquier carpeta, por si alguien pone la carpeta de datos dentro del repositorio.

## Arranque automático con systemd y quiosco con Chromium
En Windows el arranque automático son dos tareas del Programador de tareas (`instalar_tarea.ps1`). En Linux son dos servicios de usuario de systemd, en `scripts/linux/`:

| Archivo | Qué hace |
|---|---|
| `dexservatorio.service` | Corre el supervisor del servidor. systemd lo reinicia si se cae (`Restart=on-failure`), y al detenerlo cierra supervisor y servidor juntos (`KillMode=control-group`). |
| `dexservatorio-navegador.service` | Corre `scripts.navegador_quiosco`, que en Linux abre Chromium con `--kiosk` cuando el servidor responde y lo vuelve a abrir si se cierra. Arranca con la sesión gráfica (`graphical-session.target`). |
| `instalar_servicio.sh` | Instala y habilita los dos servicios para el usuario actual. Se ejecuta solo a mano. `--probar` muestra los servicios sin tocar nada y `--solo-servidor` deja fuera el del navegador. |
| `quitar_servicio.sh` | Los detiene, los deshabilita y quita sus archivos. No borra logs, el origen ni el perfil del navegador. |

- **Plantillas:** los `.service` tienen la marca `__RAIZ__`, y `instalar_servicio.sh` la reemplaza por la carpeta del programa al copiarlos a `~/.config/systemd/user/`. Así el repositorio no lleva rutas con nombre de usuario. El instalador se niega si la ruta tiene `%`, comillas o barras invertidas.
- **Variables:** las variables del programa (por ejemplo `DEXSERVATORIO_DATOS`) van una por línea en `~/.config/dexservatorio/entorno`, que es opcional.
- **Sin direcciones:** los servicios no llevan direcciones de video. El origen sale del archivo privado del usuario (ver "Origen de la cámara en Linux").
- **Pasos con sudo:** el instalador no usa `sudo` ni los ejecuta, solo los indica.
  - `sudo loginctl enable-linger <usuario>` hace que el servidor arranque al encender aunque nadie inicie sesión.
  - El inicio de sesión automático del usuario del quiosco en GDM (`/etc/gdm3/custom.conf`, `AutomaticLoginEnable=true` y `AutomaticLogin=<usuario>`) es necesario para que se abra el navegador.
- **Chromium:** en Ubuntu 22.04 (JetPack 6) `chromium-browser` es un paquete snap. Su perfil va en `~/snap/chromium/common/dexservatorio-navegador`, porque snap no lo deja escribir en carpetas ocultas de la casa del usuario. Se agregan `--disable-infobars`, `--check-for-update-interval=31536000` y `--password-store=basic` para que no aparezcan avisos que nadie puede cerrar en un quiosco sin teclado.

## TensorRT y medición de cuadros por segundo
En un Jetson, TensorRT es lo que da los cuadros por segundo. El motor de TensorRT solo sirve para la GPU y la versión de TensorRT donde se crea, así que se exporta en el propio Jetson, nunca en Windows.

- **Exportar:** `.venv/bin/python -m scripts.exportar_tensorrt`. Crea `models/modelo_aves_humedal.engine` desde el `.pt`, con imgsz 640, precisión FP16 (`quantize=16`), lote 1 y tamaño fijo. Después comprueba que el motor carga, que detecta sobre un cuadro vacío en memoria y que tiene las mismas clases que el `.pt`.
  - Se niega a correr fuera de un Jetson (salvo `--forzar`) y a reemplazar un motor que ya existe (salvo `--reemplazar`).
  - Borra el `.onnx` intermedio solo si lo creó él.
  - Necesita, una sola vez y con internet:
    - `.venv/bin/python -m pip install --no-deps -r requirements-jetson-exportar.txt` (`onnx` 1.23.2, `onnxslim` 0.1.99, `protobuf` 7.36.2 y `ml_dtypes` 0.7.0, revisados contra PyPI para Python 3.10 en aarch64).
    - La rueda de ONNX Runtime con GPU para JetPack 6 que indica la guía de Ultralytics: `.venv/bin/python -m pip install --no-deps https://github.com/ultralytics/assets/releases/download/v0.0.0/onnxruntime_gpu-1.23.0-cp310-cp310-linux_aarch64.whl`.
  - El script revisa que estén y dice cómo instalar lo que falte. Con el programa sin internet, Ultralytics no puede instalar nada solo (`YOLO_OFFLINE`).
- **Usarlo:** el servidor elige solo con `DEXSERVATORIO_TENSORRT`, que vale `auto` por defecto.
  - `auto` usa el motor si el equipo es un Jetson y el archivo existe. En Windows sigue usando siempre el `.pt`.
  - `si` exige el motor y, si falta, el arranque se detiene con un mensaje claro. `no` usa siempre el `.pt`.
  - Con el motor, `DEXSERVATORIO_IMGSZ` debe quedar en 640 (o sin definir). Si no, el arranque se detiene.
  - El log del supervisor dice `modelo: tensorrt` o `modelo: pytorch`.
- `.gitignore` ignora `*.engine` y `*.onnx`.
- **Medir:** `.venv/bin/python -m scripts.medir_fps`. Mide 10 minutos por defecto (`--segundos`), con el mismo modelo, imgsz y confianza que el programa, sobre `DEXSERVATORIO_VIDEO_SOURCE` o el video de prueba (`--origen`).
  - Muestra cuadros por segundo promedio, mínimo, percentil 5, mediana y máximo (por ventanas de 1 s), resolución, RAM máxima del proceso, CPU promedio y la memoria de GPU que reserva PyTorch.
  - Con TensorRT la memoria del motor no se ve desde PyTorch. Para la GPU del Jetson se deja `tegrastats` corriendo en otra terminal.
  - Todo es en memoria y no se guarda ningún cuadro.
- **Prueba en Windows:** el script se probó en este PC con el `.pt`, 15 s sobre `demo_aves_v2.mp4` (1280x720), y dio 64,8 cuadros por segundo de promedio y 59 de mínimo. Es solo una prueba de que el script funciona, no una medición oficial: no se cerraron los programas que usan la GPU ni duró 10 minutos.

## Paquete para Linux
`scripts\empaquetar.bat` sigue armando el paquete de Windows, que ahora deja fuera `scripts\linux`. Para el Jetson hay otro empaquetador, en Python, que se puede correr desde Windows:

```
.venv\Scripts\python.exe -m scripts.empaquetar_linux [carpeta de destino]
```

- Sin destino crea `Dexservatorio_paquete_linux` junto a la carpeta del proyecto, y al lado `Dexservatorio_paquete_linux.tar.gz`. Si alguno de los dos ya existe, se detiene sin borrar nada.
- **Contenido:** el código (`backend`, `config`, `scripts` y `scripts/linux`), `docs`, los cuatro `.sh` de la raíz, `requirements-jetson.txt`, `requirements-jetson-exportar.txt`, `README.md`, la interfaz compilada (`frontend/dist`), la semilla, las clases del modelo, `demo_aves_v2.mp4` con `CREDITOS.md`, el modelo `.pt`, un `LEEME.txt` con los pasos y una base limpia creada desde la semilla (6 especies y 0 avistamientos, el script lo comprueba).
- **Fuera:** no lleva `.venv`, `.bat`, `.ps1`, `requirements.txt`, pruebas, `.git`, código fuente de la interfaz, `__pycache__`, motores de TensorRT, `.onnx`, el origen de la cámara ni `cisne.mp4`.
- **El `.tar.gz` es el que se lleva al Jetson:** guarda los `.sh` con permiso de ejecución y fin de línea LF, y todo dentro de una carpeta `dexservatorio`. Así `tar -xzf <archivo>.tar.gz -C ~` deja el programa en `~/dexservatorio`, una ruta simple para systemd. Si se copia la carpeta en vez del `.tar.gz`, se pierden los permisos y hay que dar `chmod +x` a los `.sh`.
- **Prueba en este PC:** se generó en una carpeta temporal y dio 80,8 MB la carpeta y 78,5 MB el `.tar.gz`.

## Primero: diagnóstico
Al tener el equipo, lo primero es `./diagnostico_jetson.sh`. Imprime en un solo bloque, para copiarlo completo:
- modelo del Jetson, Jetson Linux (L4T) con su JetPack, versión del paquete `nvidia-jetpack` y sistema,
- Python del sistema (y si sirve para el programa) y el de `.venv`,
- CUDA y TensorRT,
- memoria, disco libre y modo de energía,
- Docker, si este usuario lo puede usar, el runtime `nvidia` y si ya está la imagen del programa,
- si la GPU responde,
- direcciones de red.

Solo lee: no instala nada, no usa `sudo` y no baja imágenes. Por eso la GPU se prueba con lo que ya exista: dentro de la imagen del programa si está, con la instalación nativa si existe, o solo viendo que el dispositivo de la GPU existe. Si algo no se puede saber, dice "no disponible".

## Forma principal: Docker
En el Jetson la forma principal es Docker, con la imagen oficial de Ultralytics. Esa imagen ya trae PyTorch con CUDA, TensorRT, ONNX Runtime con GPU y OpenCV preparados para el JetPack, que es lo más difícil de instalar a mano. La instalación nativa (`instalar_requisitos_jetson.sh`, ver "Instalación en el Jetson") queda como segunda opción, y todo lo demás de este documento sigue valiendo.

### Imágenes de Ultralytics para Jetson
Tomadas de la guía de Ultralytics para Jetson y comprobadas en Docker Hub el 2026-12-07. Se usan las etiquetas fijadas a la versión del proyecto (8.4.183), no las `latest`, que cambian. El Python, la versión de Jetson Linux y las ruedas de cada imagen se leyeron del historial de la imagen en Docker Hub, sin bajarla.

| Etiqueta | JetPack | Jetson Linux | Python | Descarga comprimida | ¿Sirve? |
|---|---|---|---|---|---|
| `ultralytics/ultralytics:8.4.183-jetson-jetpack6` | 6 | R36.4 | 3.10 (torch 2.10, ONNX Runtime GPU 1.23, TensorRT de apt) | unos 7,1 GB | Sí, es la que usa `iniciar_jetson.sh` |
| `ultralytics/ultralytics:8.4.183-jetson-jetpack5` | 5 | R35.4 | 3.8 | unos 5,9 GB | No: el programa necesita Python 3.10 |
| `ultralytics/ultralytics:8.4.183-jetson-jetpack4` | 4 | R32.7 | 3.8 | unos 2,3 GB | No: el programa necesita Python 3.10 |
| `ultralytics/ultralytics:8.4.183-nvidia-arm64` | 7.1 (Thor) | | | unos 11,9 GB | No: según Ultralytics es solo para PyTorch, su TensorRT no funciona en Jetson |

Ultralytics indica qué JetPack sirve en cada equipo: JetPack 6 sirve para Jetson AGX Orin, Orin NX y Orin Nano. Jetson Nano, TX2 y Xavier no llegan a JetPack 6.

### Cómo funciona `iniciar_jetson.sh`
- **JetPack:** lo detecta con `/etc/nv_tegra_release` (R36 es JetPack 6) y, si no está, con la versión del paquete `nvidia-jetpack`.
- **Imagen del programa:** construye `dexservatorio-jetson:8.4.183-jp6` con `docker/Dockerfile.jetson` sobre la imagen de Ultralytics. Solo le agrega lo que el servidor web necesita (`docker/requirements-docker.txt`: FastAPI, Uvicorn, Pydantic y sus dependencias, mismas versiones que `requirements-jetson.txt`). El programa no va dentro de la imagen: se monta como volumen, así un cambio no obliga a reconstruirla.
- **Arranque:** usa `--runtime nvidia` para la GPU y `--network host`, así el servidor sigue escuchando solo en `127.0.0.1` del Jetson. Corre con el mismo usuario dueño de los archivos (`--user`), para poder leer el origen guardado con permisos 600.
- **Volúmenes:**
  - la carpeta del programa, de solo lectura,
  - `data` (base y video) y `models` (modelo y motor de TensorRT), con escritura,
  - la carpeta de datos del usuario (`~/.local/share/dexservatorio`, con el origen, los logs y la configuración de Ultralytics), montada en `/datos`,
  - `/etc/localtime` y `/etc/timezone` del Jetson, de solo lectura y solo si existen, para que la página de estadísticas muestre la hora local y no la de UTC.
- **Sin puertos publicados:** el lanzador no usa `-p` ni `--publish`. Con `--network host` las peticiones a `/estadisticas` llegan desde `127.0.0.1` y la página queda cerrada para el resto de la red, igual que en Windows. Una prueba revisa que no aparezca un `-p`. La base se lee en solo lectura también dentro del contenedor, porque la página abre su conexión con `mode=ro`.
- **Modos:**
  - Sin opciones: corre el programa con la cámara guardada. Docker lo vuelve a levantar al encender el equipo (`--restart unless-stopped`), así que no hace falta `dexservatorio.service`. Solo se instala el servicio del navegador con `scripts/linux/instalar_servicio.sh --docker`, que usa el Python del sistema. Por eso el lanzador del navegador ya no necesita `psutil` para arrancar.
  - `--demo`: corre con el video de prueba y 10 s por ficha.
  - `--detener`: lo detiene.
  - `--exportar` y `--medir`: corren `scripts.exportar_tensorrt` y `scripts.medir_fps` dentro del contenedor.
  - `--probar`: revisa todo y muestra el comando de Docker sin arrancar nada.
- **Revisiones antes de arrancar:** Docker instalado y usable por el usuario, runtime `nvidia`, JetPack reconocido, internet si falta la imagen, y que la GPU responda dentro de un contenedor (`torch.cuda.is_available()`). Si algo falla, dice qué falta y cómo instalarlo, y ofrece el modo CPU (con `--cpu`, o preguntando si la terminal es interactiva). En modo CPU usa Docker sin GPU y, si no hay Docker, la instalación nativa si existe.

### Llevar la imagen en un pendrive, sin internet
La red del tótem no tiene internet. La imagen se prepara antes, en un Jetson con JetPack 6 e internet, y se copia:

1. En el Jetson con internet: `./iniciar_jetson.sh --probar` y después `./iniciar_jetson.sh --demo`, que construye la imagen la primera vez. Luego `./iniciar_jetson.sh --detener`.
2. Guardarla comprimida en el pendrive: `docker save dexservatorio-jetson:8.4.183-jp6 | gzip > /media/<usuario>/<pendrive>/dexservatorio-jetson.tar.gz`. Ocupa varios GB, así que el pendrive necesita al menos 16 GB y formato exFAT o ext4 (FAT32 no acepta archivos de más de 4 GB).
3. En el Jetson del tótem, sin internet: `docker load -i /media/<usuario>/<pendrive>/dexservatorio-jetson.tar.gz`. `docker load` acepta el archivo comprimido con gzip.
4. Comprobar con `docker image ls dexservatorio-jetson` y arrancar con `./iniciar_jetson.sh`. Como la imagen ya existe, no necesita internet.

La imagen solo sirve para Jetson con JetPack 6 (ARM64). Construirla en un PC con Windows o x86 necesitaría emulación de ARM64 y no está preparado.

## Instalación en el Jetson (segunda opción, sin Docker)
Supone un Jetson con JetPack 6.1 o 6.2 (Jetson Linux R36.4) y la cuenta del usuario del quiosco. Lo que necesita `sudo` lo hace a mano el administrador.

1. **Sistema (con sudo, una vez):** `sudo apt update` y `sudo apt install python3-venv python3-pip libopenblas-dev chromium-browser`. TensorRT y su paquete de Python (`python3-libnvinfer`) vienen con JetPack. Si `python3 -c "import tensorrt"` falla, se instala `nvidia-jetpack` o el paquete de TensorRT de JetPack.
2. **Copiar el programa:** se lleva el `.tar.gz` de `scripts.empaquetar_linux` y se descomprime en la casa del usuario del quiosco con `tar -xzf <archivo>.tar.gz -C ~`. Queda en `~/dexservatorio`.
3. **Entorno de Python (con internet, una vez):** `cd ~/dexservatorio` y `./instalar_requisitos_jetson.sh`. Revisa Python 3.10, OpenBLAS y la versión de JetPack. Antes de crear o descargar nada revisa que un `.venv` que ya exista funcione y que respondan pypi.org y el sitio de las ruedas de torch (una rueda local no necesita internet). Crea `.venv` con acceso a TensorRT del sistema e instala `requirements-jetson.txt`, torch y torchvision. Al final muestra si PyTorch ve la GPU y si encuentra TensorRT.
4. **Prueba rápida:** `./iniciar_demo.sh` abre la demostración con el video de prueba, y `./detener_demo.sh` la cierra.
5. **TensorRT (con internet, una vez):** instalar `requirements-jetson-exportar.txt` y la rueda de `onnxruntime-gpu` (ver "TensorRT y medición de cuadros por segundo"), y después `.venv/bin/python -m scripts.exportar_tensorrt`. Desde ahí el servidor usa el motor solo.
6. **Medir:** con los demás programas cerrados, `.venv/bin/python -m scripts.medir_fps` durante 10 minutos, con `tegrastats` en otra terminal. Se anotan los resultados en `docs/decisiones.md`.
7. **Cámara:** `.venv/bin/python -m scripts.configurar_origen` guarda la dirección de la cámara en el archivo privado del usuario.
8. **Arranque automático (opcional):**
   - `scripts/linux/instalar_servicio.sh --probar` para revisar, y después sin `--probar`.
   - Con sudo: `sudo loginctl enable-linger <usuario>` y el inicio de sesión automático de ese usuario en GDM.
   - Reiniciar y comprobar que se abre el quiosco.

## Lista de comprobación en el Jetson
- [ ] `./iniciar_jetson.sh --probar` reconoce JetPack 6, encuentra Docker con el runtime `nvidia` y la GPU responde dentro del contenedor.
- [ ] `./iniciar_jetson.sh --demo` construye la imagen (o la carga del pendrive), muestra la demostración y `./iniciar_jetson.sh --detener` la cierra.
- [ ] Con `docker save` y `docker load` la imagen pasa por pendrive a un Jetson sin internet y arranca.
- [ ] `cat /etc/nv_tegra_release` dice R36.4 (JetPack 6.1 o 6.2). Si dice otra versión, elegir ruedas de torch con `TORCH_WHL` y `TORCHVISION_WHL`.
- [ ] `./instalar_requisitos_jetson.sh` termina con "CUDA disponible: si" y muestra la versión de TensorRT.
- [ ] El log del supervisor (`~/.local/share/dexservatorio/logs/supervisor.log`) dice `Plataforma: jetson aarch64`, `modelo: tensorrt` después de exportar, e `imgsz: 640`.
- [ ] `./iniciar_demo.sh` muestra la interfaz con el video de prueba, las fichas rotan cada 10 s y la ficha va al lado contrario del ave.
- [ ] `./detener_demo.sh` deja el puerto libre. Un `kill -9` al supervisor también cierra el servidor.
- [ ] `scripts.exportar_tensorrt` crea el motor y el servidor lo usa. Con `DEXSERVATORIO_TENSORRT=no` vuelve al `.pt`.
- [ ] `scripts.medir_fps` da al menos 15 cuadros por segundo constantes (RNF-01) con el video de prueba y con la cámara real.
- [ ] `scripts.configurar_origen` deja `origen.txt` con permisos `-rw-------` y el servidor abre la cámara. La dirección no aparece en ningún log.
- [ ] Chromium abre en modo quiosco, a pantalla completa, sin barras ni avisos, y se vuelve a abrir si se cierra.
- [ ] Con los servicios instalados, al reiniciar el equipo arrancan solos el servidor y el quiosco.
- [ ] `./iniciar_red.sh` muestra una dirección que se abre desde un teléfono en la misma red.

## Lo que no se pudo probar
- La ruta Docker entera: la construcción de la imagen sobre la de Ultralytics, el contenedor con `--runtime nvidia` y `--user`, los volúmenes, el reinicio automático de Docker al encender y el paso por pendrive. En Windows solo se probaron la sintaxis de `iniciar_jetson.sh` y sus mensajes sin Docker, con JetPack 5 y en modo CPU sin instalación.
Todo esto se revisó y se probó en Windows en lo posible (pruebas de Python, sintaxis de los `.sh` con bash, `iniciar_demo.sh` y `instalar_servicio.sh --probar` en Git Bash, el paquete en una carpeta temporal y `medir_fps` con la GPU de este PC), pero nada corrió en un Jetson:

- La instalación real de `requirements-jetson.txt` y de las ruedas de torch, torchvision y ONNX Runtime en ARM64 con Python 3.10. Solo se comparó con la información de PyTorch, NVIDIA y Ultralytics.
- Que el modelo `.pt` (entrenado con Ultralytics 8.4.183 y NumPy 2) cargue con torch 2.10 de Jetson y NumPy 2.2.6.
- La exportación a TensorRT, su velocidad y si las detecciones del motor FP16 coinciden con las del `.pt` (umbral de 0,70).
- Los cuadros por segundo reales en el Jetson. Por eso no se sabe todavía si se cumple RNF-01 (15 cuadros por segundo constantes).
- El supervisor en Linux con `PR_SET_PDEATHSIG`, el lanzador con Chromium de snap, los servicios de systemd, el inicio de sesión automático y `hostname -I`.
- La lectura de la cámara RTSP con el OpenCV de pip en ARM64, que decodifica por software.
- El archivo privado del origen con permisos reales de Linux. En Windows se probó la lógica, simulando los permisos.

## Riesgos
- **Versión de JetPack:** si el Jetson trae otro JetPack (por ejemplo 5.x con Python 3.8), las ruedas de torch cambian y varios paquetes fijados no sirven. El instalador se detiene si no es R36.4, pero habría que rehacer `requirements-jetson.txt`.
- **Memoria:** un Jetson Orin Nano tiene 8 GB compartidos entre CPU y GPU. Con el servidor, Chromium y el escritorio puede quedar justo. Conviene medir la RAM con `medir_fps` y `tegrastats`.
- **Decodificación por software:** el video de la cámara se decodifica con FFmpeg en la CPU. En un Jetson chico eso puede limitar los cuadros por segundo antes que la GPU. La alternativa sería GStreamer con decodificación por hardware, que necesita un OpenCV compilado con GStreamer y no está preparado.
- **Diferencias de TensorRT:** FP16 puede cambiar un poco las confianzas respecto del `.pt`. Una especie que hoy queda justo sobre 0,70 podría quedar bajo el umbral. Hay que comparar con un video conocido antes de usarlo en el tótem.
- **Chromium de snap:** en Ubuntu 22.04 `chromium-browser` es snap, con sus límites de carpetas y un arranque más lento. Si da problemas, se puede usar otro Chromium que no sea snap.
- **Origen sin cifrar:** en Linux el origen de la cámara queda en texto, protegido solo por los permisos del sistema. Cualquiera con `root` o con la cuenta del quiosco lo puede leer.
- **Sin internet en producción:** la exportación a TensorRT y la instalación necesitan internet. Hay que hacerlas antes de llevar el Jetson a la red aislada del tótem.
