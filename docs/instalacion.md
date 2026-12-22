# Instalación

## Requisitos
- Windows 11.
- Python 3.12 (versión fijada para el proyecto).
- Tarjeta NVIDIA con controlador reciente para usar la GPU. El sistema también funciona en CPU.
- Memoria y disco: el programa usó unos 1.500 MB de RAM con la GPU, medido el 2026-12-19 en un equipo de 32 GB. El entorno de Python con GPU ocupa 4,6 GB, el modelo 20 MB y el video de demostración 71 MB. No se probó en un equipo con menos memoria.
- Node.js 22.12 o superior y Git solo se necesitan para modificar la interfaz. Para ejecutar el programa no hacen falta, porque la interfaz viene compilada en `frontend\dist`.

## Dos modos de uso
Los dos modos usan la misma instalación (entorno, modelo, base de datos e interfaz compilada) y el mismo supervisor. Cambia cómo se inician y qué navegador se usa. No se pueden tener los dos corriendo a la vez, porque comparten el puerto.

### Modo demostración (manual, no instala nada en Windows)
Para mostrar el sistema sin dejar nada configurado en el equipo.

- **Iniciar:** doble clic en `iniciar_demo.bat`.
  - Levanta el supervisor sin ventana, espera a que el servidor responda y abre la interfaz en el navegador normal, sin modo quiosco.
  - No pide datos. Usa siempre `data\videos\demo_aves_desfile.mp4` (cinco clips de aves, después las aves llegan volando de a una y al final las 6 juntas) y fija `DEXSERVATORIO_ROTACION=10`, sin importar el origen guardado ni las variables `DEXSERVATORIO_VIDEO_SOURCE` y `DEXSERVATORIO_ROTACION` que haya en la consola. Los clips y las fotos son de terceros con licencia Creative Commons y sus créditos están en `data\videos\CREDITOS.md`. Para usar otro origen se arranca por el modo instalación final o con `scripts.iniciar_servidor` (ver "Origen del video").
  - Una sola demostración a la vez: el supervisor deja su PID en `supervisor.lock`, en la carpeta de datos. Si con un doble clic se abre otra mientras la primera carga el modelo, el puerto todavía está libre, pero `scripts.revisar_arranque` ve el supervisor vivo (con psutil revisa que ese PID exista y sea `scripts.supervisor`) y muestra `La demo ya está corriendo. Espera unos 20 segundos y abre http://localhost:8000` sin arrancar nada. Un bloqueo de un supervisor que ya no existe, por ejemplo cerrado con `detener_demo.bat`, se ignora y se reemplaza. `limpiar_demo.bat` usa la misma revisión además del puerto.
  - Antes de arrancar revisa el puerto con `scripts.revisar_arranque`. Si ya corre este programa (lo reconoce por la respuesta de `/api/salud`), solo abre el navegador. Si el puerto lo ocupa otro programa, se detiene con una línea que lo nombra, por ejemplo `El puerto 8000 esta ocupado por nginx.exe (PID 42). Cierre ese programa o reinicie el PC y ejecute de nuevo.` Antes, cualquier página en ese puerto se tomaba como el servidor y el navegador abría otra cosa.
  - Si falta algo (entorno, modelo, base de datos, video de prueba o interfaz compilada), lo dice en una línea con qué hacer y se detiene. Un `.venv` que no funciona en este PC se reconoce y se indica cambiarle el nombre o borrarlo y ejecutar `instalar_requisitos.bat`.
  - Si el servidor no responde a tiempo, muestra la causa que encuentre en el log (por ejemplo `Causa: DatabaseError: file is not a database`) y la ruta del log, y cierra el supervisor para no dejarlo reintentando en segundo plano. La espera completa dura unos 3 minutos.
  - **Otras escenas (opcionales):** con la variable `DEXSERVATORIO_DEMO_ESCENA=actual` se usa el video anterior, `data\videos\demo_aves_v2.mp4`. Con `DEXSERVATORIO_DEMO_ESCENA=movimiento` se usa `data\videos\demo_aves_movimiento.mp4`. Tiene los mismos cinco clips, y en la escena final las aves recorren la pantalla con pasos y pausas variados, las del suelo intercambian lugares cruzándose una por detrás de otra, el martín pescador planea entre posaderos, y todas son un 20% más chicas. Sin la variable, o con `desfile`, se usa `demo_aves_desfile.mp4`. Otro valor se rechaza con una línea que dice qué valores sirven. Los nombres de los tres videos están en `config\settings.py` (`DEMO_VIDEOS`). Por ejemplo, en una consola: `set DEXSERVATORIO_DEMO_ESCENA=movimiento` y después `iniciar_demo.bat`. `iniciar_demo.sh` hace lo mismo en Linux. Los paquetes todavía no traen este video.
- **Detener:** doble clic en `detener_demo.bat`.
  - Primero pide un cierre ordenado con `POST /api/cerrar`, una ruta que solo acepta pedidos desde 127.0.0.1. El servidor hace su copia de respaldo al cerrar y sale. Si no responde en 2 s, o sigue corriendo a los 6 s, lo cierra a la fuerza.
  - Cierra el supervisor y el servidor con todos sus procesos y comprueba que no quede ninguno ni el puerto ocupado.
  - No cierra el navegador, que queda con la pestaña abierta mostrando que no hay conexión.
- No crea tareas, no cambia el inicio de sesión de Windows y no deja nada corriendo después de detenerlo.
- Si el sistema está instalado como tarea, se detiene con `Stop-ScheduledTask` y no con este script, porque la tarea reinicia lo que se cierra.
- Para automatizar pruebas sin abrir el navegador ni esperar una tecla ante un error, se define `DEXSERVATORIO_SIN_NAVEGADOR`.

### Modo red (abrir la interfaz desde un teléfono)
Para mostrar la interfaz en un teléfono conectado a la misma red.

- **Iniciar:** doble clic en `iniciar_red.bat`. Hace lo mismo que `iniciar_demo.bat` (siempre con `data\videos\demo_aves_desfile.mp4` y 10 s por ficha), pero el servidor escucha en todas las interfaces de la red local. Al terminar muestra la dirección con el puerto, por ejemplo `http://192.168.x.x:8000`, que se escribe en el navegador del teléfono. Solo muestra las direcciones que responden.
- **Detener:** `detener_demo.bat`, el mismo de la demostración. Si el servidor ya estaba corriendo solo en este PC, hay que detenerlo antes, porque el modo red no cambia un servidor que ya está andando.
- **Advertencia: el modo red expone el video y la API a toda la red local, sin contraseña y sin cifrado (HTTP).** Cualquier equipo de esa red puede ver el video y las fichas. Úsese solo en una red de confianza y nunca en una red pública.
- Solo `iniciar_red.bat` activa este modo, con la variable `DEXSERVATORIO_RED=1` que fija el propio archivo. Sin ella, y en todos los demás modos, el servidor escucha solo en `127.0.0.1`.
- La primera vez Windows puede pedir permiso en el firewall para Python. Se acepta solo para redes privadas. El proyecto no cambia el firewall.
- En el teléfono sirve cualquier navegador actual (Chrome, Safari, Firefox, Edge). El proyecto no usa ninguna aplicación del teléfono: la interfaz es una página web con direcciones relativas, sin nada escrito para `127.0.0.1`. Está pensada para una pantalla grande horizontal, así que en el teléfono conviene girarlo y en vertical la ficha queda angosta.

### Instalador (elige GPU o CPU)
`instalar_requisitos.bat` crea el entorno virtual `.venv` e instala solo lo necesario para ejecutar el programa: no instala las dependencias de pruebas ni de desarrollo y no necesita Node.js, porque la interfaz ya viene compilada. Las versiones salen de `requirements.txt`, así que no se repiten a mano. La decisión la toma `scripts.preparar_instalacion`, que corre antes de crear o descargar nada.

**GPU o CPU.** Lee la versión de CUDA que admite el controlador en la cabecera de `nvidia-smi` (los controladores nuevos la llaman `CUDA UMD Version` y los anteriores `CUDA Version`) y la compara con la que pide PyTorch en `requirements.txt` (la etiqueta `+cu126`, es decir 12.6).

| Caso | Qué instala | Mensaje |
|---|---|---|
| Controlador con CUDA 12.6 o más | PyTorch para GPU, unos 2,8 GB | `GPU <nombre> con CUDA 13.4: se instala PyTorch para GPU (CUDA 12.6).` |
| Controlador con CUDA menor | PyTorch para CPU, unos 300 MB | `El controlador NVIDIA admite CUDA 11.8 y la GPU necesita 12.6 o mas: se instala PyTorch para CPU. Para usar la GPU actualice el controlador NVIDIA y ejecute de nuevo.` |
| Sin `nvidia-smi` | PyTorch para CPU | `No se encontro una GPU NVIDIA (falta nvidia-smi): se instala PyTorch para CPU.` |
| `nvidia-smi` falla | PyTorch para CPU | `El controlador NVIDIA no respondio bien a nvidia-smi, puede estar mal instalado: se instala PyTorch para CPU. Para usar la GPU reinstale el controlador NVIDIA y ejecute de nuevo.` |

- Con GPU, al terminar prueba una operación real en la tarjeta. Si falla, por ejemplo con una GPU demasiado antigua para esta versión de PyTorch, se detiene con `PyTorch se instalo pero no pudo usar la GPU. Ejecute instalar_requisitos.bat /cpu para la version CPU.`
- `/cpu` instala la versión CPU aunque haya GPU. `instalar_requisitos_cpu.bat` es un atajo que hace eso mismo y acepta los mismos argumentos. `/gpu` exige la GPU y se detiene con el motivo si no sirve.
- `/probar` muestra la decisión, si hay internet y los paquetes que instalaría, sin crear ni descargar nada.

**Antes de crear o descargar nada** se detiene con un mensaje de una línea en estos casos:
- Un `.venv` que ya existe y no funciona, por ejemplo copiado de otro PC o creado con un Python que no sirve: `El .venv que ya existe no funciona en este PC (es de otro PC o de otro Python). Cambiele el nombre o borrelo y ejecute de nuevo.` El instalador no lo borra por su cuenta.
- Sin internet. Se revisa pidiendo solo la cabecera de pypi.org y del índice de PyTorch, respetando `HTTPS_PROXY` igual que pip: `Sin conexion a internet: la instalacion lo necesita una sola vez (unos 300 MB). Conecte el PC y ejecute de nuevo.`

Los tamaños se midieron el 2026-12-08 en download.pytorch.org para Python 3.12: la rueda de torch 2.14.1 pesa 2,60 GB con CUDA 12.6 y 124 MB para CPU.

**Qué Python usa.** Sin argumentos usa `py -3.12`. Si ese Python no existe, el script se detiene y muestra las opciones: instalar Python 3.12 desde python.org o indicar un `python.exe` que ya se tenga, como primer argumento (el orden respecto de `/probar` da igual):

```
instalar_requisitos.bat "D:\Python312\python.exe"
```

- Sirve Python 3.11 a 3.14, menos 3.14.1 (ver "Versiones de Python"). Con una versión distinta de 3.12 el script avisa que no está probado. Con una que no sirve se detiene antes de crear o instalar nada, con un mensaje de una línea que dice qué versión se necesita.

#### Versiones de Python
Antes de hacer cualquier cosa, el instalador y el arranque revisan la versión de Python con `scripts.revisar_python`. Lo hacen `instalar_requisitos.bat`, `iniciar_demo.bat` (y con él `iniciar_red.bat`), `scripts.iniciar_servidor` y `scripts.supervisor`. Si la versión no sirve, dicen en una línea cuál se necesita, por ejemplo: `Python 3.15.0 no sirve: se necesita Python 3.11 a 3.14 (sin 3.14.1), el programa esta probado con 3.12`. Ese módulo usa solo la biblioteca estándar y una sintaxis antigua, para dar el mensaje incluso con un Python muy viejo. Antes, con una versión que no servía, el error salía de pip o de un paquete y no decía qué hacer.

Rango revisado el 2026-12-07 contra PyPI y el índice de PyTorch, buscando para cada paquete fijado una rueda para Windows de 64 bits:

| Python | Windows y PC x86 (`requirements.txt`) |
|---|---|
| 3.9 | No: 18 paquetes piden 3.10 o más, y PyTorch 2.14.1 no tiene rueda |
| 3.10 | No: `numpy` 2.4.6, `contourpy` 1.3.3, `networkx` 3.6.1 y `starlette` 1.9.0 piden 3.11 |
| 3.11 | Sí, todas las ruedas existen |
| 3.12 | Sí, la versión probada |
| 3.13 | Sí, todas las ruedas existen |
| 3.14.0 y 3.14.2 o más | Sí, todas las ruedas existen |
| 3.14.1 | No: `networkx` 3.6.1 declara que no sirve con 3.14.1 exactamente, y pip se niega a instalarlo |
| 3.15 | No: faltan ruedas de `contourpy`, `kiwisolver`, `MarkupSafe`, `matplotlib`, `numpy`, `pydantic_core` y `PyYAML` |

Solo 3.12 está probado de verdad, las demás se revisaron por la existencia de las ruedas.
- Python 3.14 en los PC de INACAP: se subieron cuatro paquetes fijados que no tenían rueda para 3.14 (contourpy 1.3.2 a 1.3.3, kiwisolver 1.4.8 a 1.4.9, matplotlib 3.10.1 a 3.10.5 y PyYAML 6.0.2 a 6.0.3). Según el índice de PyPI, ahora los 47 paquetes de `requirements.txt` tienen rueda para 3.12 y para 3.14 en Windows de 64 bits, y PyTorch solo CPU 2.14.1 también para 3.14. Sin una rueda, pip intenta compilar el paquete y falla en un PC sin compilador.
- Lo que no se pudo probar en 3.14: la instalación y la ejecución completas. Aquí solo hay Python 3.12.7. La compatibilidad con 3.14 se revisó únicamente por la existencia de las ruedas. Falta ver que Ultralytics, PyTorch y el resto funcionen ya instalados en 3.14, y que torchvision tenga su rueda para 3.14 en el índice de CPU. Tampoco se probó 3.13.

El programa usa la GPU si el PyTorch instalado la ve y la CPU si no.

Medición en este PC (Ryzen 7 5700X, 16 hilos), ocultando la GPU con `CUDA_VISIBLE_DEVICES=-1` para que el programa elija la CPU, con un video de prueba anterior que ya no se usa ni se entrega con el programa (1280x720, 29,97 cuadros por segundo) y durante unos 2 minutos: promedio de 16,6 cuadros por segundo de inferencia, mínimo de 15,6 y máximo de 17,0. Con la GPU el sistema sigue el ritmo del video, unos 30. Durante la medición había abiertos Docker Desktop, Discord, Steam y Wallpaper Engine. Se midió con el PyTorch de CUDA sin usar la GPU, no con el paquete solo CPU, que no se instaló aquí. Es una medición informal y no reemplaza la de la Fase 5. La ficha del cisne apareció igual que con GPU. Como una pista se descarta tras 0,3 s sin detección, en un PC más lento que llegue a menos de unos 3 cuadros por segundo las aves no llegan a confirmarse.

### Llevar el programa a otro PC
`scripts\empaquetar.bat` genera una carpeta lista para copiar a otro PC, por defecto `Dexservatorio_paquete_windows` junto a la carpeta del proyecto, o la que se indique como primer argumento. Antes hay que tener el entorno, la interfaz compilada, el modelo, `data\videos\demo_aves_desfile.mp4`, `data\videos\demo_aves_v2.mp4` y `data\videos\CREDITOS.md` en este PC. Si el destino ya existe se detiene, así que para un paquete nuevo se indica otra carpeta, por ejemplo `scripts\empaquetar.bat "..\Dexservatorio_paquete_windows_2"`.

- Incluye los 5 .bat de uso diario en su raíz (`instalar_requisitos.bat`, su atajo `instalar_requisitos_cpu.bat`, `iniciar_demo.bat`, `iniciar_red.bat` y `detener_demo.bat`), el código, la configuración, los scripts internos, la documentación, `requirements.txt`, la interfaz ya compilada (`frontend\dist`, aunque Git la ignore), el modelo, `demo_aves_desfile.mp4`, `demo_aves_v2.mp4`, `CREDITOS.md` y una base limpia con las 6 especies y 0 avistamientos. La base se crea desde la semilla y nunca se copia la de trabajo. El script comprueba el resultado.
- No incluye `.git`, `node_modules`, el código fuente de la interfaz, las pruebas, los archivos de desarrollo, el dataset ni respaldos. Tampoco lleva `instalar_tarea.ps1` ni `quitar_tarea.ps1`, que son de la instalación final y no se usan en la demostración (siguen en el repositorio), ni `empaquetar.bat`.
- No borra ni pisa nada: si el destino ya existe, se detiene y lo deja como está.
- En el otro PC solo hace falta Python 3.12 e internet una vez: se ejecuta `instalar_requisitos.bat` y después `iniciar_demo.bat`. No hace falta Node.js. El paquete trae un `LEEME.txt` con esos pasos.
- Se probó generando el paquete y arrancándolo desde esa carpeta, con el entorno de este PC enlazado: respondió la interfaz, apareció la ficha del cisne a 28,8 cuadros por segundo y la base del paquete fue la que se usó, sin tocar la de trabajo. No se probó en un segundo PC.

### Qué deja fuera de su carpeta y cómo limpiarlo
Revisado el 2026-12-08 en el código y corriendo la demostración completa (`iniciar_demo.bat` y `detener_demo.bat`) con un perfil de usuario vacío.

| Qué | Dónde | Cuándo | `limpiar_demo.bat` |
|---|---|---|---|
| Carpeta de datos: logs, origen de la cámara cifrado (`origen.bin`), respaldos de la base y perfil del navegador del modo final | `%LOCALAPPDATA%\Dexservatorio`, o la de `DEXSERVATORIO_DATOS` | Al ejecutar | Se borra, menos la subcarpeta `respaldos` |
| Carpeta temporal del instalador | `%TEMP%\dexservatorio_instalacion_*` | Al instalar, solo si el instalador se corta a la mitad | Se borra |
| Caché de PyTorch (vacía en la prueba) | `%TEMP%\torchinductor_<usuario>` | Al cargar el modelo | Se borra |
| Caché de pip: unos 300 MB con CPU o 2,8 GB con GPU | `%LOCALAPPDATA%\pip\Cache` | Al instalar | Opcional, con una pregunta aparte y no por defecto. Se vacía con `pip cache purge`, que afecta a todos los proyectos de Python del usuario |
| Caché de CUDA | `%APPDATA%\NVIDIA\ComputeCache` | Al ejecutar con GPU, la crea el controlador | Solo aviso, la usan todos los programas con GPU |
| Reglas del firewall para `python.exe` | Firewall de Windows | Solo si con `iniciar_red.bat` se acepta el aviso de Windows | Solo aviso, se quitan con `wf.msc` como administrador |
| Tareas "Dexservatorio Servidor" y "Dexservatorio Navegador" | Programador de tareas | Solo el modo instalación final | Solo aviso, se quitan con `scripts\quitar_tarea.ps1` |
| Historial y caché de `127.0.0.1:8000` | Perfil del navegador | Al abrir la interfaz | Solo aviso |

- El programa no escribe en el registro. Las reglas del firewall y las tareas las guarda Windows.
- La configuración de Ultralytics queda dentro de la carpeta del programa (`data\ajustes_ultralytics`), porque el programa fija `YOLO_CONFIG_DIR`. Así no usa `%APPDATA%\Ultralytics`.
- La base con los avistamientos (`data\dexservatorio.db`), el `.venv` y el modelo están dentro de la carpeta del programa y el limpiador no los toca.

`limpiar_demo.bat` muestra esa lista con la ruta y el tamaño de cada cosa, y borra de forma definitiva, sin papelera, solo si se escribe `SI`. Con `/probar` solo muestra la lista.
- Se detiene si la demostración está corriendo.
- Solo borra rutas de la lista y con el nombre esperado, y no entra en carpetas con enlaces o junctions.
- Si `DEXSERVATORIO_DATOS` apunta a una carpeta que no parece la de datos (sin `logs` ni `origen.bin`), a la carpeta del programa, a la del usuario o a la raíz de un disco, no la borra y lo avisa.
- Usa el Python del `.venv` y, si ya no está, `py -3`.

### Modo instalación final (tarea de Windows y quiosco)
Para el equipo del recinto: el servidor arranca solo al iniciar sesión y Edge se abre a pantalla completa. Está descrito más abajo, en "Arranque automático al iniciar sesión" y "Navegador en modo quiosco".

### Origen cifrado y cambio de equipo
El origen del video guardado con `scripts.configurar_origen` está cifrado con DPAPI de Windows. Solo lo puede leer el mismo usuario de Windows en el mismo equipo. Si se copia el proyecto o la carpeta de datos a otro equipo, o se usa otro usuario, el archivo no se puede leer y hay que configurar el origen de nuevo con ese usuario en ese equipo:

```
.venv\Scripts\python.exe -m scripts.configurar_origen
```

### Carpeta de datos
Los logs, el origen cifrado, los respaldos y el perfil del navegador se guardan fuera del repositorio, por defecto en `%LOCALAPPDATA%\Dexservatorio`. Para guardarlos en otra carpeta (por ejemplo, en un disco que no se congela) se define la variable de entorno `DEXSERVATORIO_DATOS` con la ruta de esa carpeta.

- Se usa tal cual, sin agregar subcarpetas. Dentro quedan `logs`, `origen.bin`, `respaldos` y `navegador`.
- Se admiten variables de Windows como `%USERPROFILE%`. Una ruta relativa se cuenta desde la raíz del repositorio.
- Para una consola o una prueba: `$env:DEXSERVATORIO_DATOS = "<carpeta>"`. Para dejarla fija, como variable de entorno del usuario.
- La tarea de Windows solo ve variables de entorno del usuario, no las de una consola. `instalar_tarea.ps1` avisa si falta.
- Los respaldos de la base se hacen solos, al iniciar el programa, después de cada guardado en `/admin`, cada 6 horas mientras corre si la base cambió, y al cerrarlo con `detener_demo.bat` si la base cambió. Se guardan en la subcarpeta `respaldos`, con una copia opcional en un NAS. Ver `docs/recuperacion.md`. Al cambiar la carpeta de datos, los archivos que ya existían en la anterior no se mueven solos.

### Tamaño de análisis
Por defecto el análisis usa 640, el tamaño con que se entrenó el modelo, en GPU y en CPU. Para probar otro se define `DEXSERVATORIO_IMGSZ`, por ejemplo `$env:DEXSERVATORIO_IMGSZ = "1280"` antes de iniciar el servidor.

- Debe ser un entero múltiplo de 32 entre 320 y 2048. Con otro valor el servidor no arranca y lo dice.
- No se elige solo según la GPU o la CPU, y la confianza se mantiene en 0,70.
- 1280 se usará solo cuando el modelo se entrene a ese tamaño. Ver `docs/decisiones.md`.
- Al arrancar queda una línea `imgsz: N` en el log del supervisor.

### Tiempo por ficha
- **Cuánto dura cada ficha:** con una sola ave a la vista la ficha queda fija mientras siga detectándose. Con 2 o más aves la interfaz usa el modo desfile: cada ficha dura 6 s desde que llega el trazo (`PARADE_DWELL_MS`), unos 6,8 s en total, y al terminar la vuelta empieza de nuevo por la primera ave, sin pantalla de resumen. Esos tiempos están en `frontend/src/desfile.js` y no tienen variable de entorno.
- **`DEXSERVATORIO_ROTACION`:** sigue existiendo, con 20 s por defecto, y `iniciar_demo.bat` la fija en 10. Con el modo desfile ya no cambia lo que se ve. Solo mueve el temporizador del carrusel, que con una sola ave vuelve a elegir la misma.
- **Valores que acepta:** debe ser un número de segundos entre 5 y 60, con punto si lleva decimales. Con otro valor el servidor no arranca y lo dice.
- **Dónde se ve el valor:** `/api/aves` lo entrega en `rotation_seconds`, y al arrancar queda una línea `rotacion de la ficha: N s` en el log del supervisor.

### Base de avistamientos
La base usa el modo WAL de SQLite, así que mientras el programa corre pueden aparecer `dexservatorio.db-wal` y `dexservatorio.db-shm` junto a ella. Son parte de la base: para copiarla a mano, cierre antes el programa o copie también esos archivos.

Por defecto la base es `data\dexservatorio.db`. Para usar otra se define la variable `DEXSERVATORIO_BD` con la ruta del archivo `.db`. Sirve para correr pruebas o demostraciones sobre una copia sin ensuciar la base real.

- Es independiente de `DEXSERVATORIO_DATOS`, así que se pueden cambiar por separado.
- Se usa la ruta tal cual. Se admiten variables de Windows y una ruta relativa se cuenta desde la raíz del repositorio.
- El archivo debe existir. Si no, el servidor no arranca y pide crearlo con `scripts.cargar_semilla`, que también respeta la variable.
- La copia se saca con el servidor detenido, para que el archivo esté completo:

```
Copy-Item data\dexservatorio.db "<ruta de la copia>"
```

- Como las demás variables, la tarea de Windows solo la ve si está definida como variable de entorno del usuario. En la instalación final normalmente no se define.

### Estadísticas de avistamientos
Con el servidor andando, la página `http://127.0.0.1:8000/estadisticas` muestra el total de avistamientos, las especies registradas, la especie más vista, el último avistamiento, gráficos por especie, por hora del día y por día (últimos 30 días) y una tabla con los últimos 50. El botón "Descargar CSV" baja todos los avistamientos en un archivo para Excel en español (separador `;`, coma decimal y UTF-8 con BOM), con especie, nombre científico, fecha, hora y confianza.

- Es para el personal del Centro. La pantalla del visitante no tiene ningún enlace a ella, se llega escribiendo la dirección.
- Solo lee la base y nunca la modifica. Abre su propia conexión de solo lectura en cada consulta.
- Las horas salen en la hora local del equipo. La base las guarda en UTC.
- Por defecto solo responde desde el mismo equipo. Desde otra dirección responde 403.
- Para abrirla desde otro equipo de la red local hay que definir `DEXSERVATORIO_ESTADISTICAS_RED=1` y además arrancar en modo red (`iniciar_red.bat`, que fija `DEXSERVATORIO_RED=1`). Con una sola de las dos variables sigue cerrada. Igual que el modo red, queda sin contraseña ni cifrado, así que se usa solo en una red de confianza.

```
$env:DEXSERVATORIO_ESTADISTICAS_RED = "1"
iniciar_red.bat
```

### Panel de administración de fichas
Con el servidor andando, `http://127.0.0.1:8000/admin` permite editar los textos de la ficha de las 6 especies: nombre común, nombre científico, familia, estado de conservación, alimentación, hábitat y descripción.

- Es para el personal del Centro. La pantalla del visitante no tiene ningún enlace a él, se llega escribiendo la dirección.
- Solo responde desde el mismo equipo, siempre. A diferencia de las estadísticas, no se abre desde la red ni con `DEXSERVATORIO_ESTADISTICAS_RED` y el modo red, porque escribe en la base. También rechaza otro nombre en `Host` y, al guardar, exige una cabecera propia y JSON, para que otra página abierta en el navegador no pueda guardar.
- No agrega ni borra especies, porque eso exige volver a entrenar el modelo. El código de clase no se edita. Los avistamientos no se tocan: la conexión del panel solo puede actualizar la tabla `especie`.
- Cada texto es obligatorio, sin saltos de línea y con un largo máximo, medido para que la ficha se lea completa en 1366x768:

| Campo | Máximo |
|---|---|
| Nombre común | 40 |
| Nombre científico | 60 |
| Familia | 40 |
| Estado de conservación | 40 |
| Alimentación | 80 |
| Hábitat | 120 |
| Descripción | 200 |

- El cambio se ve en la ficha del tótem en unos segundos, sin reiniciar, porque la ficha se lee de la base en cada consulta.
- Al guardar, el servidor también reescribe `data/semilla_especies.json` desde la base, con el mismo formato. Así un `cargar_semilla` posterior o un paquete nuevo conservan el cambio. Si la semilla no se puede escribir, el cambio queda en la base y la página lo avisa.
- No se pueden cambiar fotos: no existe ese campo, la miniatura sale del propio video en memoria, y el proyecto no guarda imágenes en disco.

### Cuadrados de depuración en el video
El video llega al navegador sin cuadros. El seguimiento se dibuja allá con un recuadro de esquinas redondeadas. Para ver los cuadrados y el nombre de cada detección del modelo, como antes, se define la variable `DEXSERVATORIO_DEPURAR_CUADROS` en 1 antes de arrancar el servidor. Sin ella, o con cualquier otro valor, quedan apagados.

## Instalación rápida en otro PC
Para instalar y arrancar sin escribir comandos de consola:

1. Copiar la carpeta del programa al equipo. Lo más simple es generarla con `scripts\empaquetar.bat` en el PC de origen.
2. Ejecutar `instalar_requisitos.bat` (ver "Instalador"). Descarga unos 300 MB con CPU o unos 2,8 GB con GPU, una sola vez.
3. Si el modelo `modelo_aves_humedal.pt` no viene en `models\`, copiarlo ahí (también puede copiarse con `.venv\Scripts\python.exe -m scripts.copiar_modelo "<ruta del modelo original>"`). El video `demo_aves_desfile.mp4` y sus créditos `CREDITOS.md` van en `data\videos\`. El instalador todavía avisa si falta `demo_aves_v2.mp4`, el video anterior. Ese aviso no impide la demostración si está `demo_aves_desfile.mp4`.
4. Ejecutar `iniciar_demo.bat`.

El instalador elige solo la versión para GPU si el controlador NVIDIA sirve. También se puede instalar a mano siguiendo "Entorno virtual" más abajo. Las pruebas y la instalación de desarrollo están en "Pruebas", más abajo.

## Entorno virtual
Los comandos se ejecutan desde la carpeta raíz del repositorio. El entorno vive en .venv y no se sube a Git.

```
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --no-deps -r requirements.txt
```

- requirements.txt tiene las dependencias de ejecución, con PyTorch para GPU (CUDA 12.6). Para solo CPU se usa `instalar_requisitos_cpu.bat`, o `instalar_requisitos.bat`, que elige solo. Las dependencias de pruebas (pytest y httpx) están en `requirements-dev.txt`.
- Todas las versiones están fijadas, incluidas las dependencias de cada paquete. Por eso se instala con `--no-deps`: Ultralytics declara `opencv-python` y `ultralytics-platform` como dependencias, y aquí se usa un solo OpenCV (la versión headless) y no se instala la plataforma.
- La primera línea de requirements.txt apunta al índice de PyTorch con CUDA 12.6. La descarga de PyTorch pesa unos 2,6 GB.
- `pip check` muestra dos avisos esperados: Ultralytics pide `opencv-python` y `ultralytics-platform`.

Para regenerar el archivo después de cambiar dependencias se usa `pip freeze` dentro del entorno, sin los paquetes que solo usan las pruebas (pytest, pluggy, iniconfig, Pygments, httpx y httpcore).

Se usa siempre `.venv\Scripts\python.exe -m ...` y no se activa el entorno. Así se evitan problemas con los lanzadores cuando la ruta tiene espacios.

## Pruebas
Las pruebas de Windows están en el repositorio. Las de Python, en `tests/`, con `pytest.ini` en la raíz. Las de la interfaz (Vitest), junto a su código en `frontend/src/`.

```
.venv\Scripts\python.exe -m pip install --no-deps -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

Para la interfaz, con Node.js instalado y dentro de `frontend/`: `npm install`, `npm test` y `npm run lint`.

- Ninguna prueba escribe en archivos del repositorio. Las que editan fichas o la base trabajan sobre copias en una carpeta temporal, y `test_admin.py` además revisa que la semilla real no cambie.
- Algunas pruebas lanzan procesos reales, como el `.bat` de la demostración o el navegador sin ventana. Si hay una demostración corriendo en el puerto 8000, algunas de ellas se omiten.
- Última corrida, el 2026-12-19: 776 pruebas de Python y 262 de Vitest, todas aprobadas.

## Base de datos y especies
Crea la base en data/dexservatorio.db, crea las tablas y carga las 6 especies. Se puede ejecutar varias veces sin duplicar filas.

```
.venv\Scripts\python.exe -m scripts.cargar_semilla
```

## Modelo
El modelo no se sube a Git. Se copia a models/ desde su ubicación original, con verificación SHA256:

```
.venv\Scripts\python.exe -m scripts.copiar_modelo "<ruta del modelo original>"
```

El script no pisa un archivo existente y falla si la copia no es idéntica al original.

Para generar la lista de clases del modelo (data/clases_modelo.json) y poder comparar con la semilla:

```
.venv\Scripts\python.exe -m scripts.exportar_clases_modelo
```

La primera vez, Ultralytics crea su archivo de ajustes en data/ajustes_ultralytics, que Git ignora.

## Interfaz web (compilación)
Para que FastAPI entregue la interfaz en la raíz (`/`), se instalan las dependencias de Node.js y se compila una vez desde `frontend/`:

```
cd frontend
npm install
npm run build
cd ..
```

El resultado queda en `frontend/dist` (fuera de Git). El plugin de `vite.config.js` excluye `dist/demo` para no incluir videos de demostración en la compilación.

## Iniciar el servidor (sistema completo en un solo proceso)
Con la interfaz compilada y el origen del video definido (ver más abajo), todo el sistema arranca con un solo comando desde la raíz del repositorio:

```
.venv\Scripts\python.exe -m scripts.iniciar_servidor
```

- Antes de arrancar revisa la fuente de las etiquetas, la variable de entorno, la base de datos, el modelo y que las clases del modelo coincidan con la tabla especie. Si algo falla, no arranca y dice el motivo.
- Escucha solo en la dirección local (`http://127.0.0.1:8000`).
- `GET /` sirve la interfaz compilada desde `frontend/dist` (si falta compilar, responde un aviso indicando ejecutar `npm run build` sin impedir que funcionen la API ni el video).
- `GET /video` entrega el video MJPEG sin recuadros (con `DEXSERVATORIO_DEPURAR_CUADROS=1` los lleva), `GET /api/seguimiento` el canal SSE con las pistas y `GET /api/aves` la lista de aves en JSON.

## Origen del video cifrado
Para no dejar la dirección de la cámara (que puede llevar usuario y clave) en archivos ni en variables de entorno, se guarda cifrada con DPAPI para el usuario de Windows actual. Se hace una vez, desde la raíz del repositorio:

```
.venv\Scripts\python.exe -m scripts.configurar_origen
```

- Pide el origen sin mostrar lo que se escribe y solo informa el tipo guardado.
- Queda en `origen.bin` dentro de la carpeta de datos (por defecto `%LOCALAPPDATA%\Dexservatorio`), fuera del repositorio. Solo ese usuario en ese equipo puede leerlo. En otro equipo hay que configurarlo de nuevo.
- `--estado` muestra solo el tipo guardado.
- El supervisor lo usa si existe, y tiene prioridad sobre la variable de entorno.

## Supervisor del servidor
Lanza el servidor, lo vigila con `/api/salud` y lo reinicia si se cae o se traba. Se ejecuta desde la raíz del repositorio con el origen del video ya definido (cifrado o en la variable de entorno):

```
.venv\Scripts\python.exe -m scripts.supervisor
```

- Los logs quedan en la subcarpeta `logs` de la carpeta de datos (por defecto `%LOCALAPPDATA%\Dexservatorio`), sin direcciones de video.
- Para detenerlo en una consola se usa Ctrl+C, que también termina el servidor.
- Si el supervisor se termina a la fuerza, Windows cierra también el servidor, así no queda ocupando el puerto.
- Para que arranque solo al iniciar sesión se instala como tarea de Windows (ver "Arranque automático al iniciar sesión").

## Navegador en modo quiosco
Abre Microsoft Edge a pantalla completa en la página del servidor. Espera a que el servidor responda y vuelve a abrir el navegador si se cierra:

```
.venv\Scripts\python.exe -m scripts.navegador_quiosco
```

- Usa un perfil propio del navegador en la subcarpeta `navegador` de la carpeta de datos (por defecto `%LOCALAPPDATA%\Dexservatorio`), fuera del repositorio.
- `--probar` muestra los argumentos que usaría, si encuentra Edge y si el servidor responde, sin abrir nada.
- Se detiene con Ctrl+C en la consola, y también cierra el navegador.
- Los logs quedan en la subcarpeta `logs` de la carpeta de datos, sin direcciones.

## Arranque automático al iniciar sesión (Programador de tareas)
Dos scripts registran y quitan las tareas. Se ejecutan desde la raíz del repositorio con el usuario que va a iniciar sesión en el equipo.

Antes de instalar:
1. Dejar hecha la instalación (entorno, modelo en `models\`, base de datos y interfaz compilada).
2. Guardar el origen del video cifrado, porque las tareas no llevan ninguna dirección:

```
.venv\Scripts\python.exe -m scripts.configurar_origen
```

Instalar:

```
powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1 -Probar
powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1
```

- `-Probar` muestra lo que registraría, sin registrar nada. `-SoloServidor` no registra la tarea del navegador.
- `-ExecutionPolicy Bypass` vale solo para ese comando y no cambia la configuración del equipo.
- Registra `Dexservatorio Servidor` (supervisor) y `Dexservatorio Navegador` (Edge en modo quiosco).
- Se inician al iniciar sesión, con 15 segundos de retraso, con el mismo usuario que inicia sesión (el origen cifrado solo lo puede leer ese usuario) y sin permisos de administrador.
- Corren sin ventana, porque usan `pythonw.exe` del entorno virtual.
- Sin límite de tiempo, una sola copia a la vez y, si la tarea falla, se reintenta 3 veces cada 1 minuto.
- No se usa la opción "oculta" del Programador de tareas, así las tareas se ven en su lista y se pueden administrar.
- La definición de las tareas no contiene direcciones de video.
- Si falta el origen, el modelo o la interfaz compilada, avisa antes de registrar.

Probar sin reiniciar el equipo:

```
Start-ScheduledTask -TaskName 'Dexservatorio Servidor'
Get-ScheduledTaskInfo -TaskName 'Dexservatorio Servidor'
Stop-ScheduledTask -TaskName 'Dexservatorio Servidor'
```

Cerrar sesión y volver a entrar también prueba el inicio automático.

Quitar:

```
powershell -ExecutionPolicy Bypass -File scripts\quitar_tarea.ps1 -Probar
powershell -ExecutionPolicy Bypass -File scripts\quitar_tarea.ps1
```

Detiene las tareas si están corriendo y las quita. No borra los logs, el origen cifrado ni el perfil del navegador.

Estos scripts no configuran el inicio de sesión automático de Windows. Sin él, las tareas arrancan cuando alguien inicia sesión. Ese paso se hace aparte y a mano. Los scripts todavía no se han ejecutado en este equipo.

## Paso manual opcional: Acceso asignado de Windows 11 Pro
Como alternativa a este lanzador, Windows 11 Pro puede dejar un equipo como quiosco con Edge, con una cuenta local dedicada. No está programado ni probado en este proyecto. Se configura a mano en Configuración, Cuentas, Otros usuarios, Configurar un quiosco: se crea la cuenta, se elige Microsoft Edge, el modo de pantalla interactiva y la dirección local del servidor. En ese caso el servidor sigue arrancando con el supervisor.

## Verificación sin internet
El script `verificar_sin_red.py` carga el modelo, infiere cuadros en memoria con las conexiones bloqueadas y muestra cuántos intentos de conexión hubo. También revisa que no se haya guardado ningún archivo. El resultado esperado es cero intentos. Se ejecuta así:

```
.venv\Scripts\python.exe -m scripts.verificar_sin_red
```

Si la cámara está en la red del recinto, se agrega `--permitir <host de la cámara>` para dejar pasar solo esa conexión.

## Origen del video
El sistema lee el origen del video de la variable de entorno DEXSERVATORIO_VIDEO_SOURCE. Puede ser la ruta de un archivo .mp4, una URL http:// o https:// que entregue un flujo MJPEG, o una URL rtsp://. Si la URL lleva usuario y clave, se escribe solo en la variable de entorno y nunca en archivos del proyecto.

En PowerShell, para una sesión:

```
$env:DEXSERVATORIO_VIDEO_SOURCE = "<ruta o URL del video>"
```

## Puertos
- El servidor usa el puerto 8000, fijo en `config\settings.py` (`PORT`). En uso normal escucha solo en `127.0.0.1`. Solo `iniciar_red.bat` lo abre a la red local.
- Si otro programa ocupa el puerto, `iniciar_demo.bat` se detiene y dice cuál es.
- El programa se conecta hacia afuera solo a la cámara, por el puerto que use su flujo (RTSP suele usar 554), y al NAS de respaldos por SMB (puerto 445) si se configuró `DEXSERVATORIO_RESPALDO_RED`. Las dos conexiones son dentro de la red local.

## Desinstalar
1. Cerrar el programa con `detener_demo.bat`. Si se instalaron las tareas, quitarlas con `scripts\quitar_tarea.ps1`.
2. Ejecutar `limpiar_demo.bat`, primero con `/probar`. Borra lo que el programa dejó fuera de su carpeta y conserva los respaldos. Si ya no se necesitan, se borra a mano la subcarpeta `respaldos` de la carpeta de datos.
3. Si se configuró el NAS, quitar la credencial con `cmdkey /delete:<nombre del NAS>` y la variable `DEXSERVATORIO_RESPALDO_RED` de las variables de entorno del usuario.
4. Borrar la carpeta del programa, que contiene el entorno, el modelo, los videos y la base.
5. Si se aceptó el aviso del firewall con el modo red, quitar la regla de `python.exe` en `wf.msc`, como administrador.
