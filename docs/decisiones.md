# Decisiones del proyecto

Notas del equipo de desarrollo. Cada decisión lleva su motivo.

## Fecha y hora de los avistamientos
- La columna fecha_hora se guarda en UTC con formato ISO 8601 (YYYY-MM-DD HH:MM:SS).
- El esquema no define valor por defecto. La hora la entrega el backend.
- La conversión a hora local se hace solo al mostrar.
- Motivo: el cambio de horario de Chile hace ambigua la hora local dos veces al año y distorsionaría la ventana de 5 minutos.

## Esquema de la base de datos
- Los campos de texto sin tipo definido (nombre_comun, nombre_cientifico, familia, estado_conservacion) se declaran VARCHAR, igual que alimentacion y codigo_clase. SQLite no limita el largo.
- Todos los campos son NOT NULL. Las claves foráneas se activan en cada conexión.
- Se agrega un índice sobre avistamiento_log (id_especie, fecha_hora) para consultar rápido el último avistamiento de una especie en la ventana de 5 minutos.

## Semilla de especies
- Las 6 especies viven en data/semilla_especies.json y se cargan con `python -m scripts.cargar_semilla`.
- La carga hace un upsert por codigo_clase (ON CONFLICT DO UPDATE). Se descartó INSERT OR REPLACE porque cambiaría los id y rompería las claves foráneas.
- Antes de insertar se valida que cada especie tenga todos los campos. Si falta alguno, no se carga nada.
- Los textos que venían en minúscula en los datos originales llevan mayúscula inicial. No se cambió nada más.
- Los archivos JSON se leen y escriben con UTF-8 explícito por las tildes.

## Validación de clases del modelo
- scripts/exportar_clases_modelo.py lee las clases del modelo y genera data/clases_modelo.json con este formato: {"clases": [...], "sha256_modelo": "..."}. La lista va en el orden de los id de clase y el hash identifica el modelo del que salió.
- tests/test_clases_modelo.py compara esa lista con la semilla (mismos nombres y mismo orden). Si el archivo no existe, la prueba se omite y así se informa. Con el archivo generado la prueba pasa.
- Resultado: las 6 clases del modelo coinciden con los codigo_clase de la semilla, en el mismo orden.

## Entorno de Ultralytics
- Ultralytics se carga siempre con backend/inferencia/entorno.py, que prepara el entorno antes de importarlo.
- YOLO_CONFIG_DIR apunta a data/ajustes_ultralytics, una carpeta dentro del proyecto ignorada por Git. No se toca el archivo de ajustes global del usuario.
- Al importarse, Ultralytics comprueba si hay internet resolviendo nombres de dominio. Con YOLO_OFFLINE en true esa comprobación no se hace.
- Se apaga el envío anónimo de datos de uso (ajuste sync) y las carpetas runs, weights y datasets de sus ajustes apuntan a la carpeta ignorada.

## Copia del modelo
- El modelo original queda fuera del repositorio y no se modifica. En models/ se trabaja con una copia.
- La copia se hace con `python -m scripts.copiar_modelo`. El script abre el original solo para lectura, no pisa un destino que ya exista y compara el SHA256 de origen y destino.
- Resultado de la copia real: 20323333 bytes, SHA256 A28471B1916CCAC4B33E43A35D936FE539D63C4C9A2C5DC313ED5EB54DB2D4AB en el original y en la copia. El hash, el tamaño y la fecha de modificación del original eran los mismos antes y después.
- El modelo base es YOLO26 en tamaño s (yolo26s). Se leyó del registro del entrenamiento y de los datos guardados dentro del propio archivo, que coinciden.
- El archivo .pt no se sube a Git.

## Dependencias de la Fase 2
- Versiones exactas: torch 2.14.1+cu126, torchvision 0.29.1+cu126, ultralytics 8.4.183 (la versión con que se entrenó el modelo), opencv-python-headless 4.11.0.86, numpy 2.4.6, FastAPI 0.162.0, Starlette 1.9.0 (anterior a FastAPI 0.162.0, así la pareja ya convivía) y Uvicorn 0.54.0. El resto de las versiones es el conjunto que ya funcionaba junto en este equipo.
- Ultralytics se instala con `--no-deps` y no se instala `ultralytics-platform`. Se revisó el código de Ultralytics: ese paquete solo se importa de forma diferida si alguien pide sus clases, y no se usa en la predicción.
- SciPy no está entre los requisitos declarados de Ultralytics. En el código solo se usa de forma opcional y existe un reemplazo con NumPy.
- Se comparó cada requisito declarado de los 47 paquetes con la lista instalada. No falta nada. Los únicos dos que no estaban en la lista de instalación (packaging y colorama) ya estaban en el entorno desde la Fase 1.
- Las 47 versiones tienen rueda para Python 3.12 en Windows. PyTorch se instala desde el índice oficial de CUDA 12.6.
- OpenCV headless 4.11.0.86 trae FFmpeg. Se verificó abriendo un flujo MJPEG por HTTP servido en memoria desde el propio equipo (15 cuadros leídos), comprobando que una lectura congelada se corta a los 2 segundos con el tiempo de espera configurado, y revisando que la biblioteca de FFmpeg incluida contiene el soporte RTSP. La lectura de un flujo RTSP real queda para cuando haya una fuente disponible.
- requirements.txt y requirements-dev.txt salen de pip freeze. Las pruebas usan httpx para la API.

## Inferencia
- El dispositivo "auto" resuelve a la GPU 0 si PyTorch ve CUDA y a la CPU si no. Un valor explícito ("cpu" o el número de GPU) se respeta tal cual.
- El detector llama a Ultralytics con la confianza mínima de 0.70, el tamaño de imagen del entrenamiento y todas las opciones de guardado apagadas (save, save_txt y save_crop). Recibe cuadros en memoria y devuelve objetos Detection con el código de clase, la confianza de 0 a 1 y el recuadro en píxeles.
- Al cargar el modelo se hace una primera inferencia con un cuadro vacío en memoria para que los primeros cuadros reales no sean lentos.
- Sin internet al inferir: scripts/verificar_sin_red.py bloquea desde Python las conexiones y la resolución de nombres (connect, connect_ex, create_connection, getaddrinfo y gethostbyname), cuenta los intentos y compara los archivos del repositorio y las imágenes o videos de la carpeta temporal antes y después. La prueba tests/test_inferencia.py lo ejecuta en un proceso aparte.
- Resultado: con el entorno de este proyecto hubo 0 intentos al importar y cargar el modelo y 0 al inferir 5 cuadros, usando la GPU, sin archivos nuevos ni carpeta runs. Como control, importar Ultralytics sin YOLO_OFFLINE produjo 2 intentos (resolución de dos nombres de dominio), lo que confirma que el contador funciona.
- Con una cámara por la red del recinto, la verificación se ejecuta con --permitir y la dirección de la cámara, que es la única conexión permitida.

## Lista estable de aves
Retirada. Esta lista (estabilizador.py y la constante DETECTION_CONFIRM_FRAMES) se reemplazó por el seguimiento, descrito en "Seguimiento de aves", y su código y sus pruebas se borraron. Queda como registro de lo que se decidió entonces.
- La lista tiene una entrada por especie. Si hay varios ejemplares de la misma especie, cuenta como una y se usa la detección de mayor confianza.
- Una especie entra a la lista tras DETECTION_CONFIRM_FRAMES cuadros seguidos con detección (3). Un cuadro sin verla antes de entrar reinicia la cuenta.
- Una vez dentro, sale solo si pasan más de DETECTION_HOLD_SECONDS sin verla (2,0 segundos). Un cuadro sin detección no la quita, así la lista no parpadea.
- Estos dos valores son iniciales y se calibran con video real. La medición formal es de la Fase 5.
- El orden de la lista es el de entrada de cada especie, para que no se reordene cuando cambian las confianzas.
- La confianza de una entrada es la de la mejor detección del último cuadro en que se vio y se mantiene mientras la especie está retenida.
- Cada entrada tiene un campo visible (se vio en el último cuadro) y un campo para la miniatura, que se conserva mientras la especie siga en la lista.

## Seguimiento de aves
Plan completo en docs/plan_seguimiento.md. Aquí quedan los valores y su motivo.
- Medición con cisne.mp4 (1280x720, 29,97 cuadros por segundo, 157,7 s, 4728 cuadros) corriendo el detector en cada cuadro con el umbral de 0,70. Hubo detección en el 60,3% de los cuadros, con hasta 4 aves a la vez. Detecciones por clase: cisne 3501, tagua 152, martín pescador 104, queltehue 38. Solo 3 cuadros tuvieron dos nombres distintos sobre la misma ave con recuadros casi iguales (IoU mayor a 0,5).
- El modelo alterna el nombre de una misma ave cuadro a cuadro. Casos reales: un ave que oscila entre tagua y queltehue (entre 30,7 s y 34 s) y otra entre cisne y tagua (entre 120 s y 127 s). Por eso la pista sigue por posición y la especie se decide por mayoría dentro de la ventana de 2 s.
- Huecos entre cuadros con detección de una misma ave (3738 huecos): 3549 entre cuadros consecutivos, 3712 de hasta 0,3 s, 16 entre 0,3 s y 0,5 s y 10 entre 0,5 s y 1 s. Con TRACK_GAP_SECONDS en 0,3 s se tolera el 99,3% de los huecos. Con 0,5 s la tagua aparece 3 veces como confirmada en vez de 1, así que se deja 0,3 s.
- Asociación: IoU mínimo de 0,3 si el nombre es el mismo y de 0,5 si es otro, más un respaldo por distancia entre centros (hasta 0,5 de la diagonal del recuadro, solo con el mismo nombre). Con 0,3 también para otro nombre, el ave del centro que aparece a los 30,9 s (IoU de 0,33 con el segundo cisne que sale de cuadro) se pega a la pista de ese cisne y se pierde una pista (70 en vez de 71, sin la tagua confirmada). Con 0,4 y 0,5 quedan separadas.
- Proporción de la especie ganadora en la ventana de 2 s (TRACK_SPECIES_DOMINANCE). En la primera ventana de 2 s, 18 de las 22 pistas del análisis sin conexión tienen 100% y una 98%. Las otras tres tienen 76% (cisne con tagua), 69% (tagua con queltehue) y 51% (tagua con cisne). Como la confirmación se reevalúa en cada cuadro, las de 69% y 51% igual se confirman unas décimas de segundo después, cuando una ventana posterior llega a 71%. Corrección: una nota anterior decía que con 0,70 esas dos no se confirmaban, y era falso. En la corrida con el reloj del pipeline las tres se confirmaron con ventanas de 75% (a los 2,02 s), 71% (a los 2,22 s) y 71% (a los 2,53 s). En el análisis sin conexión, con 0,80 o más ya no se confirma la tagua del ave que alterna con queltehue, y con 0,90 se pierden 2 pistas de cisne.
- El valor es 0,70 y es provisional. El margen frente a las ventanas ambiguas es de menos de un punto, así que no se ajusta con este solo video. Se calibra en la Fase 5 con video de la cámara real. Vive como constante en config/settings.py.
- La confirmación se reevalúa en cada cuadro con la ventana de los últimos 2 s mientras la pista siga viva, así una pista que empieza ambigua puede confirmarse más tarde si un nombre pasa a dominar. Una vez confirmada, la especie ya no cambia.
- La confianza guardada y mostrada es el promedio de todos los cuadros de la pista que tuvieron la especie ganadora, sin contar los cuadros con otro nombre.
- Una pista confirmada que se pierde pasa a "perdiendo" y reutiliza la retención de DETECTION_HOLD_SECONDS (2,0 s). Una pista sin confirmar se descarta a los 0,3 s sin detección y no deja registro.
- Con 0,3 s de tolerancia, 71 pistas totales y 22 confirmadas (21 de cisne y 1 de tagua). Hubo alguna ave confirmada durante 90,8 s de los 157,7 s.
- Al inicio de cada paso se descartan las pistas que ya pasaron su tiempo sin verse, antes de asociar. Así un ave que aparece en el mismo lugar después de una pausa larga (por ejemplo una caída del video) es una pista nueva y vuelve a necesitar sus 2 s.
- El pipeline usa el seguidor en lugar de la lista estable anterior. Se deja una entrada por especie: si hay dos aves de la misma especie, se muestra y registra la que se ve y, entre ellas, la que se confirmó primero, para que la ficha y la miniatura no salten de una a otra. El orden de la lista es el de la primera confirmación de cada especie. Lo que se registra y lo que muestra la ficha es solo lo confirmado, con el promedio de la pista.
- La miniatura se sigue cambiando solo cuando llega un cuadro mejor, comparando la confianza de ese cuadro y no el promedio de la pista.
- Corrida real del servidor con cisne.mp4 sobre una copia de la base (DEXSERVATORIO_BD), con la base real intacta (mismo SHA256). Una pasada de 157,7 s. Los tiempos de esa corrida (17,8 s y 32,3 s) se tomaron con el reloj de quien consultaba la API, que empezó a contar después de que el servidor ya estaba leyendo el video, y no se pueden comparar con la hora del video. Medido con el reloj del pipeline en una segunda corrida: el primer cuadro del cisne a los 16,59 s, confirmado a los 18,59 s y visible en la lista pública a los 18,64 s. En las 24 confirmaciones de esa corrida (23 de cisne y 1 de tagua) el tiempo entre el primer cuadro de la pista y su confirmación fue de 2,000 s como mínimo. El análisis sin conexión dio 22 confirmaciones y la corrida en tiempo real 24 porque los cuadros llegan con otro ritmo. En la corrida del servidor el cisne entró a la lista 6 veces. No se confirmó ni registró martín pescador ni queltehue, que con la lista anterior sí entraban. La copia recibió 2 registros: cisne (0,954) y tagua (0,901), uno por especie por la ventana de 5 minutos. Cuadros por segundo informativos: promedio 29,9 y mínimo 27,3 (el video va a 29,97, no es una medición de rendimiento). Al detener no quedaron procesos ni el puerto ocupado.
- La lista estable anterior se retiró en un commit aparte, con sus pruebas y la constante DETECTION_CONFIRM_FRAMES. DETECTION_HOLD_SECONDS se mantiene porque la usa el seguimiento.

## Canal de seguimiento y cuadrado de depuración
- GET /api/seguimiento es un canal SSE (text/event-stream, sin caché). Manda un mensaje por cada cuadro procesado con la secuencia, el ancho y el alto del cuadro y las pistas activas. Cada pista lleva su id, su estado (analizando, confirmada o perdiendo), su edad en segundos medida con el reloj del pipeline, si se ve en ese cuadro y su recuadro en píxeles del cuadro. No lleva el nombre de la especie, porque el nombre aparece solo en la ficha.
- La interfaz suma a la edad el tiempo transcurrido desde que llegó el mensaje, así el recuadro no depende de la cadencia del canal.
- Una pista que aún se analiza y no se ve en un cuadro sigue publicada hasta 0,3 s con visible en falso. Una pista confirmada que se pierde se publica como perdiendo hasta que termina la retención de 2 s.
- Si el video se detiene, el pipeline vacía las pistas pasada la retención de 2 s y avisa por el canal. Mientras no hay cambios, el canal manda un comentario cada 10 s para mantener la conexión.
- El video ya no lleva el cuadrado ni el nombre. Con la variable DEXSERVATORIO_DEPURAR_CUADROS en 1 (constante DEBUG_BOXES de config/settings.py) vuelven a dibujarse. Apagado, el JPEG es el cuadro sin tocar, así que además se ahorra el dibujo en cada cuadro.

## Anillos de seguimiento en la interfaz (reemplazados por el recuadro, ver más abajo)
- Esta sección es histórica: los anillos, sus constantes `RING_*`, `anillos.js` y `TrackingRings.jsx` ya no existen. Se dejan las medidas porque el retraso de 0,4 s, el fundido de 150 ms y el desvanecimiento de 300 ms siguen iguales en el recuadro.
- Los anillos son una capa SVG sobre el video, con la lógica en frontend/src/anillos.js (pura y con pruebas) y el dibujo en TrackingRings.jsx. Se recalculan en cada cuadro de animación del navegador y usan la edad que manda el servidor más el tiempo desde que llegó el mensaje, así no dependen de la cadencia del canal.
- Valores iniciales, todos constantes de anillos.js: 4 arcos por anillo con un hueco del 35% de cada sector, giro máximo de 120 grados en el primer segundo y regreso en el segundo, cierre de arcos en 250 ms, desvanecimiento en 300 ms, radio del anillo de afuera igual a 0,6 veces el lado mayor del recuadro del ave y el de adentro al 80% del de afuera, con un mínimo de 36 px y un máximo de 200 px (antes: 1,1 veces la media diagonal, 78% y un máximo del 45% del lado menor de la pantalla, que dejaba anillos de 314 px sobre un cisne de 522 px de ancho). Los cuatro valores están juntos al principio de frontend/src/anillos.js (RING_OUTER_SIDE_RATIO, RING_INNER_RATIO, RING_MIN_OUTER_RADIUS_PX y RING_MAX_OUTER_RADIUS_PX), con un comentario de cómo cambiarlos. Colores: blanco mientras se analiza y amarillo (#ffeb3b) al confirmarse, con un trazo oscuro (#0b1215) más ancho debajo.
- Un anillo sin mensajes nuevos por 1,5 s se desvanece solo, para que no queden anillos congelados si el video se corta.
- La ficha se pide al servidor en cuanto un anillo se confirma y no espera al siguiente ciclo de 1 s. Si la página se abre cuando la pista ya estaba confirmada, el anillo aparece cerrado, sin animación.
- Desfase medido con cisne.mp4 en el navegador de la aplicación (1280x720, sin recorte), con el cuadrado de depuración encendido para tener el ave marcada dentro del propio video. En 300 muestras con una sola pista visible, la distancia entre el centro del anillo y el centro del cuadrado del cuadro que se está viendo fue de 10,7 px de media, 27 px en el percentil 95 y 347 px como máximo, con recuadros de 535 px de diagonal en promedio (2% y 5%). Con la pista ya confirmada la media fue de 7,3 px y mientras se analizaba de 17,6 px. La distancia entre el recuadro del último mensaje del canal y el cuadrado del video fue casi igual (11,9 px de media), así que el desfase viene de que el video y los mensajes no llegan en el mismo instante y no del dibujo. El último mensaje del canal tenía 29 ms de antigüedad en promedio y 52 ms en el percentil 95. El máximo de 347 px corresponde a muestras sueltas y no se analizó su causa.
- Retraso de los anillos (aplicado): los anillos se dibujan solo cuando la pista lleva 0,4 s de vida (RING_DELAY_SECONDS en anillos.js), para no marcar detecciones sueltas que desaparecen enseguida. Medido con cisne.mp4 en el análisis sin conexión (71 pistas, 22 se confirman y 49 mueren sin confirmar): sin retraso aparecen anillos en las 71 pistas, y con 0,3 s en 41, con 0,4 s en 37 y con 0,5 s en 37. De las 49 que mueren, aparecerían anillos en 49, 19, 15 y 15 respectivamente, y los segundos con anillo sobre pistas que no se confirman bajarían de 35,8 s a 19,4 s, 16,5 s y 15,0 s en el video de 157,7 s. Con 0,4 s se logra casi lo mismo que con 0,5 s (mismo número de pistas con anillo y 1,5 s más de anillo sobre pistas que mueren), así que 0,4 s es el punto razonable. Las 22 pistas que se confirman se siguen confirmando a los 2,0 s y no cambian la ficha ni el registro, solo el anillo aparece 0,4 s después. Por eso entra con un fundido de 150 ms (FADE_IN_MS) y el giro sigue la edad real de la pista: el primer cuadro dibujado ya lleva el giro que le toca a sus 0,4 s y no empieza de cero. Quedarían 15 pistas con anillos que mueren, la mayor de 1,84 s. De las 49 que mueren, 31 tienen el cisne como especie principal y 12 duran entre 1,0 s y 1,84 s: son aves reales que entran o salen del cuadro y no falsos positivos, así que ningún retraso razonable las separa. Solo se evitarían con un tiempo de confirmación mayor, que cambia el producto. Es un análisis sin conexión sobre las detecciones guardadas de cisne.mp4, no una corrida del servidor.
- Hallazgo de rendimiento: con dos transmisiones (video y seguimiento) preguntando cada 10 ms si había un cuadro nuevo, la inferencia bajó de 30 a entre 1 y 5 cuadros por segundo apenas se abría la interfaz en el navegador. Se reprodujo solo con curl, con las dos transmisiones juntas, y con un intervalo de 50 ms volvía a 30. La causa probable es la competencia entre el hilo de inferencia y los despertares constantes del servidor por el intérprete de Python, pero no se midió por separado. Se cambió a un sistema de avisos: el pipeline avisa en cada cuadro publicado y las transmisiones esperan ese aviso, con una revisión de respaldo cada 0,25 s. Con eso la interfaz completa abierta mantiene 30 cuadros por segundo. Con una pestaña de la interfaz anterior (sin canal de seguimiento) ya andaba bien, por eso el problema apareció con el canal nuevo.

## Caché de la interfaz compilada
- Un navegador (en especial el perfil propio del modo quiosco, que guarda su caché) seguía mostrando la interfaz anterior hasta un Ctrl+F5. FastAPI ahora entrega index.html y los demás archivos sin hash con Cache-Control no-cache, que no impide guardarlos pero obliga a preguntar al servidor antes de usarlos. Si no cambiaron, el servidor responde 304 sin reenviar el archivo.
- Los archivos de assets llevan el hash en el nombre, así que se envían con max-age de un año e immutable. Si cambian, cambia el nombre y el nuevo index.html apunta al nuevo.
- La API y el video siguen con no-store. Al recompilar no hace falta reiniciar el servidor, porque lee la carpeta compilada en cada petición.
- Se comprobó contra el servidor real: index.html y / con no-cache, el JS de assets con max-age de un año e immutable, la API con no-store y una petición con If-None-Match responde 304 con no-cache.

## Demostración fija, modo red e instalador solo CPU
- iniciar_demo.bat usaba siempre data\videos\demo_aves_v2.mp4 (antes cisne.mp4, ver "Video de demostración"). Hoy usa `demo_aves_desfile.mp4`, ver "Modo desfile" y `DEMO_SCENE_DEFAULT` en `config/settings.py`. Fija DEXSERVATORIO_VIDEO_SOURCE, DEXSERVATORIO_IGNORAR_ORIGEN_GUARDADO=1 y DEXSERVATORIO_ROTACION=10, y el supervisor, con esa variable, no lee el origen cifrado. Sin ella el origen guardado sigue teniendo prioridad, como en la instalación final. Probado con un origen guardado inexistente y la variable apuntando a otro video: la demostración reprodujo cisne.mp4 a 30 cuadros por segundo.
- iniciar_red.bat reutiliza iniciar_demo.bat con DEXSERVATORIO_RED=1. Es la única forma de activar el modo red: el servidor escucha en 0.0.0.0 (constante NETWORK_HOST de config/settings.py, el único lugar del código donde aparece) y no en 127.0.0.1. Esto cambia la regla de que el servidor escucha solo en 127.0.0.1: sigue siendo el valor por defecto en todos los modos y el modo red es una excepción pedida, explícita y avisada. Expone el video y la API a la red local sin contraseña ni cifrado, y por eso el .bat lo avisa antes de arrancar y docs/instalacion.md lo deja escrito.
- El .bat muestra solo las direcciones del PC que responden en el puerto, ordenadas con las 192.168 primero (scripts/ip_local.py). El firewall de Windows no se toca: la primera vez puede pedir permiso y quien opera decide. Se probó el modo red de verdad en este PC: el servidor escuchó en 0.0.0.0, la interfaz, la API y el canal SSE respondieron por la dirección 192.168 de la red local, y la demostración normal volvió a escuchar solo en 127.0.0.1. Hay una regla de firewall que permite python.exe pero el servidor corre con pythonw.exe, así que Windows pudo mostrar un aviso de firewall. Además del PC, el .bat lista direcciones de adaptadores virtuales (Docker, Hyper-V, VPN) y la del teléfono es la 192.168. No se probó desde un teléfono real, solo la interfaz en un tamaño de teléfono.
- instalar_requisitos_cpu.bat instala solo requirements.txt con --no-deps y PyTorch desde el índice de CPU, con las versiones leídas de requirements.txt (sin la etiqueta de CUDA). No se ejecutó la instalación en este PC para no tocar su entorno con GPU. Se probó con /probar, que lista lo que instalaría sin crear nada, y la elección de dispositivo se comprobó ocultando la GPU.
- Medición en CPU: 16,6 cuadros por segundo de promedio (mínimo 15,6) con la GPU oculta, en un PC de 8 núcleos. Cumple el mínimo de 15 cuadros por segundo de RNF-01 por poco, y fue informal, de unos 2 minutos y con Docker, Discord, Steam y Wallpaper Engine abiertos.

## Paquete para otro PC
- scripts\empaquetar.bat copia solo lo necesario con robocopy, sin los __pycache__, y no usa ninguna orden que borre o reemplace: si la carpeta de destino existe, se detiene. La base se crea desde la semilla con scripts.cargar_semilla apuntando a la carpeta del paquete (DEXSERVATORIO_BD) y se verifica que quede con 6 especies y 0 avistamientos. No se copia nunca la base de trabajo, que tiene avistamientos de prueba.
- Se incluye frontend\dist compilado y no el código fuente de la interfaz, para que el otro PC no necesite Node.js. Quien quiera modificar la interfaz trabaja en este repositorio.
- Una prueba automática genera el paquete en una carpeta temporal y revisa lo que tiene, lo que no tiene y la base. Se saltea si faltan el modelo, el video o la interfaz compilada, que no viajan con Git.

## Limpieza para la demostración
- Para dejar el repositorio solo con lo necesario para ejecutar, la documentación y el README, se movió a una carpeta fuera de él (Dexservatorio_respaldo_dev, junto a la carpeta del proyecto) y no se borró nada: la carpeta tests con las pruebas de Python, pytest.ini, requirements-dev.txt, las pruebas de Vitest (frontend/src/carousel.test.js y anillos.test.js), scripts/instalar_dependencias.bat, scripts/iniciar_sistema.bat y scripts/verificar_sin_red.py (reemplazados por instalar_requisitos_cpu.bat e iniciar_demo.bat, o solo de verificación), frontend/public (una copia de 37,9 MB de cisne.mp4 para el modo demostración de la interfaz) y la caché de pytest.
- Los archivos movidos están con la misma ruta que tenían, y el respaldo trae un LEEME_RESTAURAR.txt con el comando para devolverlos. También se puede deshacer con git revert del commit de limpieza.
- Se dejaron en el repositorio a propósito scripts/copiar_modelo.py y scripts/exportar_clases_modelo.py (el mensaje de error del arranque manda a usar el primero y el segundo depende de él) y los scripts de la instalación final (supervisor, tarea de Windows, navegador en modo quiosco y origen cifrado), que forman parte de lo documentado aunque la demostración no los use. No se tocaron frontend/node_modules ni .venv, que son lo que permite compilar y ejecutar, ni la base de trabajo.
- Antes de moverlas, la suite completa dio 429 pruebas de Python y 56 de Vitest aprobadas. Las menciones a archivos de pruebas (tests/...) en las demás secciones de este archivo se refieren a archivos que ahora están en el respaldo.

## Descripciones de las especies
- El texto provisional "Información ornitológica pendiente de validación final." se reemplazó en data/semilla_especies.json y en frontend/src/demoData.js. La base de trabajo se actualizó solo en el campo descripcion de cada especie, con un respaldo antes, y los 32 avistamientos de prueba quedaron iguales (se comparó cantidad, fechas y suma de confianzas).
- Cuatro textos (cisne de cuello negro, tagua común, queltehue y martín pescador grande) los entregó el equipo y sus nombres científicos coinciden con los de la base. El del chucao (Scelorchilus rubecula) se reemplazó después por un texto del equipo, que incluye un tamaño aproximado de 19 cm. El de la loica (Leistes loyca) lo redactó el equipo de desarrollo con datos generales y sin cifras, y falta que alguien lo verifique.
- Cada descripción tiene 2 o 3 frases y no repite la alimentación ni el hábitat, que van en sus propios campos.

## Python 3.14 en los PC de INACAP
- Consultando PyPI, con Python 3.14 en Windows de 64 bits cuatro paquetes fijados solo tenían código fuente: contourpy 1.3.2, kiwisolver 1.4.8, matplotlib 3.10.1 y PyYAML 6.0.2. Se subieron a la primera versión de la misma serie con rueda para 3.12 y 3.14: contourpy 1.3.3, kiwisolver 1.4.9, matplotlib 3.10.5 y PyYAML 6.0.3. Son cambios menores, de parche (y de matplotlib, de la serie 3.10.x).
- Los pines de requirements.txt siguen saliendo de pip freeze: las mismas cuatro versiones se instalaron en el entorno del proyecto, que importa bien matplotlib, PyYAML y Ultralytics, y pip check solo muestra los dos avisos de siempre. La suite completa (el respaldo de pruebas corrido contra el repositorio) dio 431 pruebas aprobadas y 2 fallos esperados, porque esas dos pruebas buscan archivos que ya no están en el repositorio.
- instalar_requisitos_cpu.bat acepta la ruta de un python.exe como argumento. Sin ella usa py -3.12 y, si no existe, muestra las opciones. Acepta Python 3.11 a 3.14 (numpy 2.4.6 pide 3.11 o más) y avisa que solo 3.12 está probado.
- No se probó nada en Python 3.14 real. Falta confirmar la instalación y la ejecución allí.

## Los .bat de uso diario en la raíz
- instalar_requisitos_cpu.bat, iniciar_demo.bat, iniciar_red.bat y detener_demo.bat están en la raíz del proyecto y del paquete, para abrirlos con doble clic sin entrar a scripts. Cada uno toma la raíz de su propia carpeta (%~dp0.) y no la carpeta de arriba. Lo que se usa por dentro sigue en scripts: los módulos Python, empaquetar.bat y los de la instalación final.
- El paquete no lleva instalar_tarea.ps1 ni quitar_tarea.ps1 (siguen en el repositorio) ni empaquetar.bat, que sin el código fuente de la interfaz ni el entorno del proyecto no serviría allá.
- Las menciones anteriores a scripts\iniciar_demo.bat y similares en este archivo se refieren a estos mismos archivos, que ahora están en la raíz.

## Animación de entrada de la ficha (barrido y escritura)
- Reemplaza a la entrada anterior (deslizamiento de 260 ms con datos escalonados, 540 ms en total), que resultaba demasiado rápida y no se notaba. Ahora la ficha se descubre con un barrido de 400 ms hecho con clip-path y después los textos se escriben letra por letra con un cursor de bloque.
- La escritura se hace con una letra por elemento, dibujadas una sola vez por React y mostradas por CSS con un retraso calculado (`--start` más el número de letra por `--ms`). Se descartó un render por letra porque gastaría CPU mientras corre la inferencia. El texto completo ocupa su lugar desde el inicio, así que el alto no cambia (medido: 652 px en los 8 instantes revisados). Las palabras no se cortan, así el salto de línea es el mismo que sin escritura.
- Las velocidades pedidas (25 ms por letra en nombres y campos, 10 ms en la descripción) no caben en los 3 s máximos: con los textos reales son unos 7 s. Se puso un tope de 2500 ms de escritura y, al ver que casi no se notaba (unos 6,4 ms por letra), se subió `TYPING_MAX_MS` a 4500 ms. Sumado al barrido la última letra sale a los 4,9 s y todas las velocidades se bajan en la misma proporción. Efecto real con las 6 especies: entre 13,1 y 14,4 ms por letra en nombres y campos y entre 5,2 y 5,8 ms en la descripción (la pausa de 60 ms entre textos, el encabezado y las etiquetas también cuentan dentro del tope, por eso no son 11 ms). Subir `TYPING_MAX_MS` hace la escritura más visible a costa de un total más largo.
- Error corregido: en tiempo real, con la demostración del cisne, la escritura se detenía al llegar a "FA" (unas 67 letras, hacia el primer segundo) y el resto quedaba invisible. Las pruebas con reloj congelado no lo vieron porque ahí se fijaba el tiempo de cada animación a mano. Causa: cada letra se mostraba con una animación de 1 ms con salto (`steps(1, end)`), que solo da el valor final cuando el progreso es exactamente 1. Con retrasos con decimales, el navegador deja algunas animaciones terminadas con progreso 0,99999999 y esa letra se quedaba en opacidad 0 para siempre. No era una actualización de datos, ni el cleanup de un efecto, ni un estado marcado antes de tiempo: no hubo ninguna mutación del DOM ni animaciones canceladas, y las 387 animaciones sí empezaron. Corrección: las letras y el apagado del cursor usan un degradado lineal de 1 ms, que aunque termine en 0,99999 queda visible.
- Además se agregó una red de seguridad que no depende del CSS: un vigilante con el reloj del navegador marca la ficha como escrita (`is-typed`) 150 ms después del tiempo previsto y sin cursor (`is-calm`) tras el cursor final, y si el navegador cancela las animaciones se muestra el texto completo al tiro. El reloj de la escritura parte una sola vez por ave, así que los datos nuevos de la misma ave no lo reinician. Las pruebas de esa lógica son de Vitest (sin DOM), y el error de redondeo se comprobó midiendo en el navegador, letras visibles contra esperadas cada 100 ms.
- Medido en tiempo real con la demostración (sin reloj falso): antes del arreglo la cuenta se quedaba en 67 de 387 letras en las 5 fichas observadas. Después del arreglo, con el tope anterior de 2500 ms, las letras visibles siguen a las esperadas con 2 letras de diferencia como máximo y llegan a 387 a los 3,0 s. Con el tope de 4500 ms llegan a 387 a los 5,0 s con carga ligera, y con la CPU muy cargada (cuadros a unos 9,4 por segundo, más exigente que los 15 pedidos) la ficha quedó completa a los 5,3 s.
- También se escriben el encabezado y las etiquetas de los campos, como indica el orden pedido. Entre un texto y otro hay una pausa de 60 ms con el cursor parpadeando, que cuenta dentro del tope.
- Para no repetirla con la misma ave, la ficha se vuelve a crear solo cuando cambia el ave mostrada (una clave que sube en cada aparición). Mientras es la misma ave, las actualizaciones solo cambian el texto, y no se vuelve a escribir. Se comprobó con el servidor real: tras varias actualizaciones seguía el mismo elemento y no había animaciones nuevas.
- El carrusel no rota la ficha mientras se escribe. La ficha avisa cuándo empieza y cuándo termina (con el reloj del navegador, no con un temporizador aparte) y la rotación pendiente se reintenta cada 100 ms.
- Un lector de pantalla recibe el texto completo en un elemento oculto y las letras sueltas se marcan con aria-hidden.
- prefers-reduced-motion quita el barrido, la escritura y el cursor: la ficha aparece completa. La parte de JavaScript tiene pruebas. La del CSS no se pudo comprobar con la opción del sistema encendida, porque el navegador de pruebas no permite activarla.
- Se comprobó con los 5 tamaños (1280x720, 1366x768, 1920x1080, teléfono vertical y horizontal) y las 6 especies, midiendo cuando la escritura ya terminó: la ficha, el encabezado y la descripción completa quedan dentro de la pantalla, sin desbordes ni desplazamiento interno.
- Las capturas se tomaron con `?lento=4`, congelando el reloj en cada instante contado desde que llega el trazo: 0, 300, 600, 1000, 1500 y 2200 ms.

## Ficha sin porcentaje de confianza
- La ficha ya no muestra la etiqueta CONFIANZA, el porcentaje ni su conteo animado. Es un cambio solo de lo que se ve: el servidor, la API (`confianza` sigue en `/api/aves`) y la base de datos no cambian, y la confianza mínima de 0,70 sigue decidiendo qué se detecta y se registra.
- (Reemplazado por la sección "Ficha sin hora" más abajo.) La barra de datos quedó con la hora sola, en una fila con la etiqueta a la izquierda y la hora a la derecha, a todo el ancho de la ficha. La fecha no viene en los datos de la API: la hora que se muestra la calcula la interfaz con el reloj del navegador cuando el ave aparece, así que no se agregó una fecha inventada.
- Se quitaron `countUpValue`, `COUNT_DELAY_MS` y `COUNT_DURATION_MS` de `frontend/src/ficha.js`. Los tiempos de la escritura no cambian, porque el conteo corría en paralelo y no los afectaba.

## Recuadro de esquinas redondeadas en vez de anillos
- Los dos anillos de arcos se reemplazaron por un rectángulo de esquinas redondeadas sobre el recuadro del ave (el mismo que llega por `/api/seguimiento`). Se eliminó todo el código de anillos: arcos, giro, constantes `RING_*` y el CSS `.ring-*`. La lógica quedó en `frontend/src/recuadro.js` y el dibujo en `TrackingBox.jsx`.
- Medidas: margen del 6% del lado mayor del recuadro del ave, igual en los 4 lados y con mínimo de 8 px (se eligió el lado mayor y no cada lado por separado para que el margen se vea parejo). Radio de esquina del 20% del lado menor, entre 10 y 30 px y nunca más de la mitad del lado menor. Trazo de 3 px con contorno oscuro de 7 px a 0,4 de opacidad debajo y un brillo de 4 px en blanco translúcido. Todo son constantes con nombre al principio de `recuadro.js`.
- Seguimiento suave: interpolación exponencial de la posición y el tamaño con constante de 90 ms y tiempo entre cuadros acotado a 100 ms, así un cuadro lento del navegador no da un salto. La primera vez el recuadro aparece directo en su lugar, el estado de las pistas que ya no existen se limpia en cada cuadro y con `prefers-reduced-motion` no hay suavizado.
- Un ave pegada al borde del cuadro dejaba el trazo cortado por la pantalla. Por eso el rectángulo se mete dentro de la pantalla a 4 px del borde (`SCREEN_EDGE_INSET_PX`). Si el ave está completamente fuera de la pantalla no se dibuja nada.
- Los tiempos son los de siempre: aparece a los 0,4 s con fundido de 150 ms, pasa de blanco a amarillo en 250 ms al confirmar y se desvanece en 300 ms si el ave se va.
- Destello al confirmar: un rectángulo redondeado que crece un 22% desde su centro y se desvanece, más un brillo amarillo leve (8 px) en el borde del recuadro. El destello parte del recuadro suavizado que se veía en el momento de confirmar.
- Trazo viajero: sale del punto donde la recta entre el centro del recuadro y el punto de anclaje de la ficha cruza el borde del rectángulo redondeado (se calcula sobre el borde redondeado y no sobre la esquina recta, que queda hasta 12 px más afuera). Si el punto de anclaje queda dentro del recuadro, el trazo no se pasa de ahí, así que con un ave pegada a la ficha casi no hay recorrido. El resto del viaje y la entrada de la ficha no cambiaron: la ficha sigue apareciendo a los 470 ms.
- Hay pruebas de la geometría del rectángulo (margen, esquinas, límites y recorte a la pantalla), del suavizado (fracción por cuadro, acotado de 100 ms, primera vez, limpieza) y del punto de salida del trazo (borde recto y diagonal, ancla dentro). El CSS con prefers-reduced-motion sigue sin poder probarse con la opción del sistema encendida.

## Ficha sin hora, espacio repartido y escritura más rápida
- La ficha ya no muestra la hora, así que la barra de datos desapareció entera (la que tuvo HORA y CONFIANZA). No se agregó la fecha. Es un cambio solo de lo que se ve: el servidor, la API y la base no cambian. Se quitó también el código de la interfaz que calculaba esa hora (`seenAt` y `formatChileTime` en `carousel.js`), que ya no se usaba, y se ajustó su prueba.
- Para que no quede un hueco donde estaba la barra, la miniatura ocupa el espacio que sobra: crece desde su alto de antes hasta un máximo (24 rem en pantallas grandes y 15 rem en las bajas) y la descripción sigue pegada abajo. En el teléfono vertical la ficha tiene alto automático y simplemente queda más baja. En el teléfono horizontal no hay miniatura, así que se subieron un poco las letras y el espacio entre bloques para aprovechar el alto.
- La escritura baja de 4500 a 3000 ms (`TYPING_MAX_MS`) y la pausa entre textos de 60 a 40 ms (`ELEMENT_GAP_MS`, la misma proporción de 2/3). Con las 6 especies quedan unos 9 ms por letra en nombres y campos (8,7 a 9,6) y unos 3,6 ms en la descripción, y la última letra sale a los 3,4 s (400 ms de barrido más 3000 ms), menos de los 3,5 s pedidos. El resto de la animación no cambió. Ambas siguen siendo constantes de `escritura.js`.
- Hay una prueba que lee la semilla de las 6 especies y comprueba que la última letra sale antes de 3,5 s en todas.

## Secuencia de destello y trazo viajero al confirmarse
- Cuando una pista se confirma y la ficha va a aparecer, se agrega: destello (300 ms), trazo viajero de 450 ms que sale del anillo exterior y llega al borde de la ficha, y destello de llegada. La ficha se crea de inmediato pero queda en espera (clase is-held, invisible) hasta que llega el trazo, y recién entonces corre su animación de entrada. Así el diseño de la ficha y su posición ya están medidos cuando el trazo calcula su punto de llegada.
- El trazo sale 20 ms después de confirmarse y dura 450 ms, así que la ficha se retrasa 470 ms (límite pedido: 500 ms). La primera versión usaba 40 ms de salida y daba 490 ms, demasiado justo. Medido a velocidad normal: la ficha queda lista a los 8 ms y su animación de entrada empieza a los 477 ms.
- Solo se crea la secuencia si no hay ficha a la vista, no hay otra secuencia en curso y el sistema no pide menos movimiento. La ficha la usa una sola vez: si rota por el carrusel o se oculta y vuelve con la misma secuencia aún vigente, no se repite. Una página que se abre con un ave ya confirmada también la muestra, porque la ficha aparece en ese momento.
- Todo lo de la secuencia se mide con performance.now y no con temporizadores sueltos, así que un solo factor (?lento=4 en la dirección) la hace más lenta para revisarla. Lo mismo permitió congelar el reloj en cada instante para tomar las capturas a 0, 150, 300, 450, 600 y 900 ms.
- El trazo mide el 8% del largo de la curva. En pantalla de 1280x720 con la ficha a unos 200 px del anillo, eso es un segmento de unos 15 px, que se ve como un destello pequeño con cola corta. Si se quiere más largo, sube COMET_LENGTH_FRACTION.
- Hay pruebas de la curva (extremos, largo, avance por fracciones del largo real, 8% del segmento), de los tiempos y de la regla de una secuencia por ficha. El CSS con prefers-reduced-motion sigue sin poder probarse con la opción del sistema encendida.

## Registro de avistamientos
- Ventana fija de 5 minutos por especie, contada desde su último registro (no se extiende mientras el ave sigue a la vista). Un ave que se queda 20 minutos genera un registro cada 5 minutos. Si pasan exactamente 5 minutos, ya se puede registrar otra vez.
- La ventana se calcula en segundos enteros, igual que lo que se guarda en la base.
- El último registro de cada especie se lee de SQLite la primera vez que se necesita. Así la ventana sigue valiendo si se reinicia el sistema.
- Solo se registran especies con una pista confirmada (ver "Seguimiento de aves"), se ven en el cuadro actual y tienen confianza de 0.70 o más. Una especie retenida que no se ve en ese cuadro no se registra.
- La confianza se guarda de 0 a 1 y la fecha en UTC con formato YYYY-MM-DD HH:MM:SS. Una hora sin zona horaria se rechaza para evitar mezclar horas locales.
- Una clase del modelo que no está en la tabla especie se ignora con un solo aviso en el log.
- Las restricciones de la base (CHECK de confianza y claves foráneas) siguen siendo la última defensa. Si una confianza fuera de rango llegara a la base, no se guarda nada.

## Pipeline y API
- Un solo proceso FastAPI. Un hilo lee el video y guarda solo el último cuadro y otro hilo toma ese cuadro, detecta, estabiliza la lista, registra los avistamientos y deja listo el JPEG con recuadros. Todo queda en memoria.
- Si llegan más cuadros de los que se alcanzan a procesar, se descartan los viejos y se procesa el último.
- Cada hilo usa su propia conexión SQLite. La conexión del registro se abre dentro del hilo que la usa.
- Un fallo al registrar en la base no corta el video. Los errores se anotan en el log como máximo una vez cada 10 segundos para no llenarlo.
- Si la cámara deja de enviar cuadros, la lista de aves se vacía pasado el tiempo de retención, igual que si no se viera ninguna.
- La miniatura de cada especie se cambia solo cuando llega una captura de mayor confianza, para que no parpadee. Vive en memoria mientras la especie está en la lista.
- GET /video entrega el MJPEG con los recuadros (multipart/x-mixed-replace). Cada cliente recibe el último cuadro disponible y nunca el mismo dos veces. Mientras no llega ningún cuadro se envía una imagen de espera con el texto "Sin señal de video".
- GET /api/aves entrega un JSON con rotation_seconds (el valor de ROTATION_SECONDS), video_status (ok o reconectando), fps_informativo y la lista aves. Cada ave lleva los campos de su ficha con los mismos nombres de la tabla especie (leídos de SQLite en cada consulta), más confianza (de 0 a 1) y miniatura (JPEG en base64 como data URI, o null).
- fps_informativo es solo un dato de diagnóstico. No es un resultado de rendimiento. La medición formal es de la Fase 5.
- Las respuestas llevan Cache-Control no-store.
- La documentación automática de FastAPI (/docs, /redoc y /openapi.json) está desactivada porque sus páginas cargan archivos desde internet.
- Todas las rutas van bajo /api y /video. Así, luego se puede servir el frontend ya compilado en la raíz sin choques con la API. No se implementó.
- El servidor escucha solo en la dirección local (HOST de la configuración). Se comprobó con un servidor de prueba: solo había un socket en escucha en 127.0.0.1 y una conexión por la dirección de red del equipo fue rechazada.
- Arranque: scripts/iniciar_servidor.py revisa antes de cargar el modelo que exista la fuente de las etiquetas (y dibuje la "í" y la "ñ"), la variable de entorno con el origen del video, la base de datos y el modelo. Después carga el modelo y comprueba que sus clases coincidan con la tabla especie. Si algo falla, no arranca y dice el motivo con un código de salida propio (CONFIG_ERROR_EXIT_CODE, 2).
- Las pruebas de la API usan httpx. Starlette avisa que ese uso está en desuso y sugiere el paquete httpx2. Queda como pendiente, sin instalar nada.

## Registro de accesos del servidor
- uvicorn anotaba una línea por cada consulta HTTP. Con la interfaz consultando /api/aves cada segundo ya son unas 86.000 líneas por día, sin contar el supervisor ni el video. El log del supervisor tiene archivos de 1 MB con 5 respaldos, así que rotaría en pocas horas y taparía los avisos.
- Se desactiva con access_log=False en scripts/iniciar_servidor.py. Siguen saliendo los mensajes de arranque, los avisos y los errores de uvicorn, igual que los mensajes del supervisor.
- Prueba: con un servidor real de uvicorn, con la opción activa cada consulta deja una línea y con la opción apagada no deja ninguna, y los mensajes "Started server process" y "Uvicorn running" siguen apareciendo.
- Medición real con la tarea programada corriendo: en 60 segundos con 59 consultas a /api/aves, 30 a /api/salud y el video abierto, el log creció 0 bytes. Desde el arranque del servidor el log tiene 5 líneas (415 bytes).
- Ya no se registra quién consulta cada dirección. Si hiciera falta depurar, se puede reactivar temporalmente con la misma opción.

## Salud del servidor
- GET /api/salud es de solo lectura. Devuelve la hora (UTC) del último cuadro leído y de la última inferencia, y los segundos transcurridos desde cada una. Los valores son null mientras no haya ocurrido ninguno.
- No usa la base de datos y no toca la lógica de detección. Solo se agregaron las marcas de tiempo en la captura y en el pipeline.
- Lectura de los valores: cuadros recientes con la inferencia detenida indican un servidor trabado. Sin cuadros recientes el problema está en la fuente de video, que el servidor ya reintenta solo, y no se reinicia nada.
- Limitación: si el hilo de captura se detuviera, se vería igual que una cámara caída. Por eso ese hilo captura sus errores y sigue leyendo.

## Supervisor del servidor
- scripts/supervisor.py lanza el servidor (python -m scripts.iniciar_servidor), lo vigila y lo reinicia si se cae o se traba.
- Espera 60 segundos tras arrancar el servidor antes de empezar a revisar la salud, porque cargar el modelo tarda. Después revisa GET /api/salud cada 15 segundos con un tiempo máximo de 5 segundos por consulta.
- Tres revisiones fallidas seguidas terminan todo el árbol de procesos y reinician. Una revisión buena pone la cuenta en cero. Una consulta sin respuesta cuenta como fallida.
- Una revisión falla cuando llegan cuadros recientes (menos de 10 segundos) pero la última inferencia fue hace más de 30 segundos. Sin cuadros recientes no se reinicia nada, porque el problema es la fuente de video y el servidor ya la reintenta cada 3 segundos.
- Tras una caída espera 5, 10, 30 y 60 segundos, y después repite 60. Si el servidor funcionó 5 minutos seguidos, la cuenta vuelve a empezar en 5.
- Solo el código de salida 2 se trata como error de configuración (falta la fuente de las etiquetas, la variable de origen, la base o el modelo, o las clases no coinciden) y se espera 5 minutos antes de reintentar. Cualquier otra caída, incluida una excepción no controlada (código 1) o un puerto ocupado, usa las esperas cortas de 5, 10, 30 y 60 segundos.
- Los logs van a la carpeta de datos del usuario (fuera del repositorio), con rotación de archivos. Todo texto que parezca una dirección (http, https o rtsp) se reemplaza por un aviso antes de guardarse, también el que sale del servidor y los errores con traza. Los errores de la consulta de salud se anotan solo con su tipo.
- Se termina el árbol completo de procesos porque en Windows el servidor arranca desde un lanzador que crea otro proceso.
- Los valores de espera están en config/settings.py y son iniciales, se calibran en las pruebas reales.
- Grupo de cierre automático: el supervisor crea un grupo de Windows (job) con cierre automático, crea el servidor detenido, lo agrega al grupo y recién entonces lo deja correr, para que todo lo que cree quede dentro. Si el supervisor termina por cualquier causa, incluso a la fuerza, Windows termina el servidor con él. Se agregó porque en una prueba real, al matar solo al supervisor, el servidor quedaba vivo y ocupando el puerto.
- Pruebas reales (supervisor lanzado a mano en una consola oculta, con video de prueba, sin la tarea y sin abrir el navegador):
  - Arranque en frío: servidor respondiendo e infiriendo a los 6,6 segundos. En reinicios, a los 5,6 segundos del lanzamiento del proceso.
  - Matar el servidor: el supervisor lo detecta en menos de 1 segundo. El servidor volvió a responder e inferir a los 11,6 segundos (espera de 5), 15,9 a 16,7 segundos (espera de 10) y 36,8 segundos (espera de 30). La diferencia viene de la espera creciente, porque cada caída duró menos de 5 minutos.
  - Puerto ocupado por otro proceso: cada intento carga el modelo y muere a los 7 segundos con código 3 (error de enlace). Se usan las esperas de 5, 10, 30 y 60 segundos y cada intento deja unas 7 líneas en el log. Nunca llega a la revisión de salud. Al liberar el puerto, el servidor volvió a los 28,8 segundos, que dependen de la espera en curso.
  - Ctrl+C en la consola del supervisor: todos los procesos terminan y el puerto queda libre en 1,1 segundos. No queda escrito el aviso final del supervisor, porque la interrupción corta el ciclo.
  - Servidor suspendido (vivo pero sin responder): tres revisiones fallidas a los 60, 75 y 90 segundos de iniciado, cada una con 5 segundos de espera. Reinicio a los 95 segundos y servidor nuevo respondiendo 85,9 segundos después de suspender el anterior. El árbol anterior desapareció completo.
  - Cierre real de un árbol de 7 procesos: 11 milisegundos, sin procesos vivos.
  - Matar solo al supervisor: falló antes del grupo de cierre (2 procesos del servidor quedaron vivos y respondiendo). Con el grupo, a los 3 segundos no quedaba ninguno y el puerto estaba libre.
- Pendiente: probar lo mismo desde la tarea del Programador de tareas, que además mete el supervisor en su propio grupo.

## Origen del video cifrado (DPAPI)
- La dirección de la cámara puede llevar usuario y clave. Para no dejarla en el repositorio, en los scripts, en los logs ni en la definición de la tarea de Windows, se guarda cifrada con DPAPI, el cifrado del propio Windows.
- scripts/configurar_origen.py pide el origen sin mostrar lo que se escribe y lo guarda en la carpeta de datos del usuario (fuera del repositorio), en el archivo origen.bin. Solo imprime el tipo (archivo, flujo MJPEG o flujo RTSP), nunca la dirección. La opción --estado muestra solo el tipo guardado.
- Solo el mismo usuario de Windows en el mismo equipo puede descifrarlo. Copiar el archivo a otro equipo o usuario no sirve. Si hay que cambiar de equipo, se vuelve a configurar.
- El cifrado se hace con ctypes y la API de Windows, sin dependencias nuevas. Se mezclan datos extra fijos (no secretos) para atar el archivo a esta aplicación. Cada cifrado agrega sal aleatoria, así el mismo texto da archivos distintos.
- El supervisor lee el archivo y entrega el origen solo al proceso del servidor, por su variable de entorno. Si el archivo existe, tiene prioridad sobre una variable de entorno ya definida. Si no existe, se usa la variable como hasta ahora. Si no se puede descifrar, se anota un aviso sin ningún dato del contenido y el servidor no arranca por falta de origen.
- Un archivo de video local no lleva clave, y puede indicarse igual por este medio o por la variable de entorno.

## Navegador en modo quiosco
- scripts/navegador_quiosco.py abre Microsoft Edge a pantalla completa con --kiosk y --edge-kiosk-type=fullscreen, apuntando a la página local del servidor.
- Usa un perfil propio del navegador en la carpeta de datos del usuario (fuera del repositorio), para que no restaure sesiones ni muestre avisos de primer uso o de cierre inesperado.
- Espera a que el servidor responda antes de abrir el navegador (consulta cada 2 segundos, sin límite). Si el navegador se cierra, vuelve a esperar al servidor y lo abre otra vez a los 5 segundos.
- Edge se busca con las variables de Windows de archivos de programa, sin rutas escritas. Si no se encuentra, avisa y termina con código 1.
- La opción --probar muestra los argumentos que usaría sin abrir nada.
- Los logs del lanzador no llevan direcciones ni puertos.
- La interfaz oculta el cursor tras 3 s sin mover el mouse (ver «Cursor visible al mover el mouse»).
- Pendiente de comprobar en pantalla: que Edge acepte todos los argumentos auxiliares (sin avisos de primer uso, de sesión cerrada ni de errores) y que el modo quiosco no deje salir con atajos. Hasta ahora se probó con procesos simulados.
- El Acceso asignado de Windows 11 Pro no se programa. Queda como paso manual opcional en la guía de instalación.

## Modo demostración y carpeta de datos
- Hay dos modos de uso con la misma instalación. El modo demostración se inicia y se detiene con dos .bat de doble clic y no instala ni cambia nada en Windows. El modo instalación final usa la tarea del Programador de tareas y el navegador en quiosco.
- iniciar_demo.bat no pide datos. El origen del video sale, en este orden, del origen cifrado guardado, de la variable DEXSERVATORIO_VIDEO_SOURCE o del primer .mp4 de data\videos. Nunca imprime el valor del origen, salvo el nombre del video de prueba que eligió él mismo. Abre el navegador normal y usa pythonw para que el supervisor no abra ventana.
- detener_demo.bat termina el árbol completo de cada supervisor y servidor de Dexservatorio y comprueba que no quede ninguno ni el puerto ocupado. En una primera versión solo cerraba procesos cuya ruta estaba dentro del proyecto. En una prueba real, con el lanzador del supervisor ya desaparecido, el supervisor quedaba vivo y habría reiniciado el servidor. Por eso ahora cierra todo lo que coincide con los módulos del supervisor y del servidor. Limitación: si hubiera dos copias del proyecto corriendo a la vez, cerraría las dos.
- No se cierra el navegador normal, porque es el del usuario.
- La carpeta de datos del usuario (logs, origen cifrado, respaldos y perfil del navegador) se cambia con la variable de entorno DEXSERVATORIO_DATOS, que se usa tal cual. Por defecto sigue siendo %LOCALAPPDATA%\Dexservatorio. Una ruta relativa se cuenta desde la raíz del repositorio y se expanden variables de Windows.
- Los scripts de la tarea leen la misma variable y avisan si solo está definida en la consola, porque la tarea no la vería.
- El origen cifrado con DPAPI solo lo lee el mismo usuario en el mismo equipo. En otro equipo hay que configurarlo de nuevo.

## Ruta de la base de avistamientos
- La base se puede ubicar en otra ruta con la variable DEXSERVATORIO_BD, que lleva la ruta del archivo. Se eligió una variable propia y no colgarla de DEXSERVATORIO_DATOS por tres razones. La base hoy vive en data\ y no en la carpeta de datos del usuario, y colgarla de esa carpeta cambiaría su ubicación por defecto para las instalaciones existentes. Los logs y el origen cifrado no tienen por qué moverse cuando solo se quiere probar sobre otra base. Y una prueba sobre una copia necesita un archivo concreto, no una carpeta.
- Sin la variable todo sigue igual y la base es data\dexservatorio.db. Las pruebas automáticas siempre usan bases temporales y no dependen de esta variable.
- El archivo debe existir antes de arrancar. Las corridas de prueba con video real se hacen sobre una copia sacada con el servidor detenido y la base real no se toca.

## Arranque automático con el Programador de tareas
- Dos tareas independientes para el usuario actual: Dexservatorio Servidor (supervisor) y Dexservatorio Navegador (Edge en modo quiosco). Así el navegador puede reiniciarse sin tocar el servidor.
- Disparador al iniciar sesión con retraso de 15 segundos. Mismo usuario que inicia sesión y sin permisos de administrador, porque el origen cifrado solo lo puede leer ese usuario.
- Sin ventana: se usa pythonw.exe del entorno virtual. Se comprobó a mano, sin la tarea, que el supervisor y el servidor funcionan bajo pythonw: ninguna ventana visible, la salida del servidor queda en el log y, al matar al supervisor, no quedan procesos. Sin consola no hay stderr, así que el log solo escribe al archivo en ese caso.
- No se usa la opción "oculta" del Programador de tareas, para que las tareas se vean y se puedan administrar. Si se prefiere ocultarlas, es agregar -Hidden en el script de instalación.
- Sin límite de tiempo, una sola copia a la vez y reintento (3 veces, cada 1 minuto) si la tarea falla.
- La definición de las tareas no lleva direcciones. El origen sale del archivo cifrado o de la variable de entorno del usuario.
- Los scripts calculan la raíz del repositorio desde su propia ubicación, sin rutas escritas. Están escritos en UTF-8 con marca de orden de bytes, para que Windows PowerShell 5.1 lea bien las tildes.
- El inicio de sesión automático de Windows no se configura. Es un paso manual aparte.
- Pendiente de comprobar en pruebas reales: iniciar la tarea con Start-ScheduledTask, que al detenerla se cierren el servidor y el navegador, y el inicio al iniciar sesión.

## Servidor de desarrollo de React (Fase 3)
- Opción A, sin cambios en el backend: configurar en Vite un proxy que reenvíe /api y /video a la dirección local y el puerto de la API. El navegador ve un solo origen.
- Opción B, con cambios en el backend: agregar CORS limitado al origen del servidor de desarrollo (por defecto Vite usa el puerto 5173, en localhost y en 127.0.0.1) y solo mientras se desarrolla. El fetch del JSON lo necesita. El video por una etiqueta de imagen no.
- En producción no hace falta ninguna de las dos si FastAPI sirve el frontend compilado en el mismo origen.

## Fuente de las etiquetas del video
- Las etiquetas de los recuadros (nombre común y porcentaje) se dibujan con Pillow y la fuente DejaVu Sans.
- Decisión: usar la copia de DejaVu Sans que viene dentro del paquete matplotlib. No se agrega ningún archivo de fuente al repositorio.
- Motivo: la fuente integrada de Pillow no tiene la "í" ni la "ñ" y las dibuja como el símbolo de carácter faltante (se comprobó dibujándolas). OpenCV tampoco puede dibujarlas.
- Depende de matplotlib, que Ultralytics exige y está fijado en requirements.txt. La fuente se ubica con una función que busca el paquete sin importarlo y sin rutas absolutas escritas. Si no la encuentra, falla con un mensaje claro.
- La licencia de DejaVu es permisiva y se distribuye con matplotlib (archivo LICENSE_DEJAVU dentro del paquete).
- El servidor revisa al arrancar, en memoria, que la fuente exista y que dibuje la "í" y la "ñ" (compara contra el símbolo de carácter faltante). Si falla, no arranca y lo dice.
- La prueba de tildes (tests/test_fuente.py y tests/test_imagen.py) es permanente.
- Si más adelante el repositorio debe ser autocontenido, la alternativa es incluir el archivo de la fuente con su licencia.

## Fuentes de video
- El origen del video se lee de la variable de entorno DEXSERVATORIO_VIDEO_SOURCE. No se guarda ninguna dirección ni credencial en el código, la documentación ni la configuración.
- Hay tres tipos de origen, que se detectan por el inicio del texto sin distinguir mayúsculas: una URL que empieza con rtsp://, una URL que empieza con http:// o https:// (flujo MJPEG) y, en cualquier otro caso, la ruta de un archivo de video.
- Reintento: si no se puede abrir o se corta la señal, se espera 3 segundos y se vuelve a intentar. Vale para los tres tipos.
- Tiempo de espera: los flujos de red tienen un tiempo máximo de 5 segundos para abrir y para leer un cuadro (CAMERA_READ_TIMEOUT_SECONDS, valor inicial). Sin él, una señal congelada dejaría la lectura colgada y no se reintentaría. En una prueba con un servidor local, cada ciclo con la señal caída duró hasta 8 segundos (5 de intento más 3 de espera). Conviene calibrar este valor con la cámara real.
- Lectura continua: un hilo lee el video sin parar y guarda solo el último cuadro, para que nunca se acumulen cuadros viejos.
- Archivos: se reproducen a su velocidad original (o a 25 cuadros por segundo si el archivo no la informa) y, al terminar, vuelven a empezar. El bucle solo aplica a archivos, no a flujos de red.
- RTSP: se pide transporte por TCP para evitar paquetes perdidos y cuadros rotos.
- Las claves de una URL (usuario:clave@ o parámetros password, pass, pwd, token y key) se enmascaran en logs y mensajes. Las claves con caracteres especiales deben ir codificadas como en cualquier URL. Si falla una lectura, el log guarda solo el tipo del error y no su texto, porque puede traer la URL.
- La prueba con un video real se omite mientras no haya archivos .mp4 en data/videos.
- Pendiente: la lectura de un flujo RTSP real no se ha probado, falta una fuente.

## Rotación de la ficha
- El backend entregará ROTATION_SECONDS dentro del JSON de la API (Fase 2).
- Motivo: el valor vive en la configuración de Python y el carrusel está en React. Así no se repite el número en dos lugares.

## Reintento de la cámara (pendiente de calibrar con la cámara real)
- Requisito: reintentar cada 3 segundos si se corta la señal.
- Situación actual: después de cada intento fallido se esperan 3 segundos, y un intento a una cámara inalcanzable puede durar hasta el tiempo de espera (5 segundos). El ciclo completo llega a 8 segundos. En una prueba local con un servidor que se cortó, las esperas fueron de 3,0 y 8,1 segundos.
- Opciones para acercarlo al requisito:
  1. Contar los 3 segundos desde el inicio de cada intento y no desde su final. El ciclo pasa a ser el mayor entre 3 segundos y lo que dure el intento.
  2. Separar el tiempo de espera de apertura (más corto, por ejemplo 2 segundos) del tiempo de espera de lectura (5 segundos).
  3. Ambas. Con apertura de 2 segundos y 3 segundos entre inicios de intento, el ciclo con la cámara inalcanzable queda en 3 segundos.
- Riesgos con una cámara de red real:
  - Muchas cámaras y aplicaciones de teléfono limitan las conexiones simultáneas, a veces a una sola. Reconectar antes de que la cámara libere la conexión anterior puede ser rechazado y alargar la recuperación.
  - Un tiempo de apertura muy corto puede dar fallos falsos si el enlace es lento (Wi-Fi o el saludo inicial de RTSP) y dejar al sistema reintentando sin conectar nunca.
  - Un tiempo de lectura muy corto puede cortar flujos sanos con pocos cuadros por segundo o con pausas largas entre cuadros clave. En RTSP esas pausas pueden ser de varios segundos.
  - Con usuario y clave incorrectos, reintentar cada 3 segundos sin parar puede bloquear la cuenta de la cámara.
  - Si la cámara pasa mucho tiempo apagada, reintentar tan seguido genera carga y ruido innecesarios.
  - Una cámara apagada o sin ruta puede tardar más que el tiempo de espera en fallar según el sistema operativo, así que el tiempo de espera es el que manda.
- Decisión: pendiente. No se cambia hasta calibrar con la cámara real.

## Tamaño de análisis (imgsz)
- El tamaño con que se analiza cada cuadro es una constante en `config/settings.py` (`DEFAULT_IMAGE_SIZE`, 640) y se cambia a mano con la variable de entorno `DEXSERVATORIO_IMGSZ`. Vale lo mismo en GPU y en CPU, y el sistema no lo elige solo según el equipo. La confianza sigue en 0,70.
- El valor debe ser un entero múltiplo de 32 entre 320 y 2048, porque la red lo exige. Si la variable tiene otro valor, el servidor no arranca y sale con el código de error de configuración, con un mensaje que dice qué se esperaba y qué se recibió. No se corrige ni se cambia a 640 en silencio. Una variable vacía se ignora.
- Al arrancar el servidor escribe una línea `imgsz: N` que queda en el log del supervisor.
- 1280 se usará solo cuando el modelo se entrene a ese tamaño. El modelo actual se entrenó a 640, y con otros tamaños se analiza a una escala distinta de la que vio al entrenar. En la prueba sobre cisne.mp4 (cisnes anotados a mano en los tramos lejanos), con el modelo actual, subir el tamaño no mejoró de forma pareja. A 1280 y 0,70 detectó el 8,6% de los cisnes de los tramos chicos contra 1,8% a 640, pero 1536 detectó menos que 640 (0,5%) y 1920 detectó el 15,1% a 32 fps en la GPU, contra 76,6 fps a 640. Debajo de unos 70 px de ancho del cisne no detectó casi nada con ningún tamaño. Las pruebas con otros tamaños se hacen con la variable y sin tocar el código.

## Tiempo por ficha
- El tiempo por ficha es una constante en `config/settings.py` (`DEFAULT_ROTATION_SECONDS`, 20) y se cambia con la variable de entorno `DEXSERVATORIO_ROTACION`, con el mismo patrón que `DEXSERVATORIO_IMGSZ`. Sin variable o vacía queda en 20.
- El valor debe ser un número entre 5 y 60. Si no lo es, el servidor no arranca y dice el motivo, y nunca se corrige solo. `/api/aves` sigue entregando `rotation_seconds` con el valor en uso.
- Motivo: con 20 s por ficha, un pase de 66 s de la escena final solo mostraba 3 fichas y media. Con 10 s salen las 6 en un solo pase, medido con el programa real.
- Hoy este tiempo ya no se ve: con una sola ave la ficha queda fija, y con 2 o más manda el modo desfile, unos 6,8 s por ficha y la vuelta se repite (ver «Modo desfile»). La variable se sigue validando y entregando en `rotation_seconds`.

## Lado de la ficha
- La ficha pasa al lado contrario del ave para no taparla. El canal `/api/seguimiento` ahora entrega `clase` en cada pista (vacía hasta que se confirma), porque sin la especie el navegador no puede saber qué recuadro es el del ave que muestra la ficha. `/api/aves` no cambia.
- Ave de referencia: la pista confirmada más grande de la especie mostrada, y a igual tamaño la más antigua. No es siempre la pista de la que sale la miniatura (esa es la más antigua), y no importa porque la miniatura no depende del lado.
- Zona central de 45% a 55% del ancho sin cambio de lado, y decisión solo al aparecer la ficha o al cambiar de especie. Con la ficha abierta solo cambia si el ave pasa 2 s seguidos dentro de la franja de la ficha, con 3 s de espera entre cambios. Así el ave que se mueve cerca del centro no hace saltar la ficha.
- En la escena final de 6 aves, medido con el programa real a 10 s por ficha: el cisne y el queltehue (columna izquierda) llevan la ficha a la derecha, la tagua y el chucao (columna derecha) a la izquierda, y la loica y el martín (centro, 50%) se quedan en el lado que ya tenía la ficha. En un pase completo no hubo ningún cambio de lado con la ficha abierta. La ficha tapa siempre a las dos aves de la columna que ocupa. No se cambió la escena, porque con tres columnas cualquier lado tapa a alguna.
- El modo demostración sin servidor no trae especie en sus pistas de mentira, así que ahí la ficha queda a la derecha.

## Video de demostración
- La demostración deja de usar cisne.mp4 y pasa a demo_aves_v2.mp4: cinco clips (cisne, tagua, queltehue, loica y martín pescador) con pausas en negro de 3 s, y al final una escena de 66 s con las 6 especies (aves recortadas sobre un fondo de humedal). Todo con licencias Creative Commons y sus créditos en data\videos\CREDITOS.md.
- Motivo: cisne.mp4 viene de un canal de YouTube sin licencia verificada y no se debe presentar ni entregar. El archivo sigue en el PC de desarrollo, fuera de Git, y ya no lo usa ningún .bat ni el empaquetado.
- Las mediciones anteriores de este documento y de instalacion.md se hicieron con cisne.mp4 y se dejan como registro, no son de la demostración actual.
- iniciar_demo.bat fija DEXSERVATORIO_ROTACION=10 solo para la demostración. Con 20 s por ficha, un pase de la escena de 66 s mostraba 3 fichas y media, y con 10 s salen las 6. iniciar_red.bat llama a iniciar_demo.bat y hereda el video y el tiempo, no necesita nada propio. La instalación final no fija el tiempo y queda en 20 s. Desde el modo desfile ese valor ya no cambia lo que se ve, ver «Tiempo por ficha».
- scripts\empaquetar.bat copia demo_aves_v2.mp4 y CREDITOS.md, y se detiene si falta alguno de los dos, porque la licencia exige citar a los autores.

## Estado de conservación
- Cisne de cuello negro: la ficha decía "Casi Amenazado (NT en Chile)" y se corrigió a "Preocupación Menor (LC)". Fuente oficial del Ministerio del Medio Ambiente (clasificacionespecies.mma.gob.cl): Cygnus melancoryphus quedó en el 16º proceso de clasificación (2019-2020), número 11 de la lista final, con categoría Preocupación Menor (LC). La propuesta definitiva fue sancionada por el Consejo de Ministros para la Sustentabilidad (Acuerdo 08/2020) y se oficializó con el Decreto Supremo N° 16/2020 del Ministerio del Medio Ambiente, publicado en el Diario Oficial el 27 de octubre de 2020. Lista final: https://clasificacionespecies.mma.gob.cl/procesos-de-clasificacion/16o-proceso-de-clasificacion-de-especies-2019/propuesta-de-clasificacion-final-16o-proceso-de-clasificacion-de-especies-silvestres/
- Chucao: Scelorchilus rubecula, Preocupación Menor (LC) en el 14º proceso (2017-2018), número 24 de la lista final, oficializado con el Decreto Supremo N° 79/2018 del Ministerio del Medio Ambiente (Diario Oficial del 19 de diciembre de 2018). Coincide con la ficha. Lista final: https://clasificacionespecies.mma.gob.cl/procesos-de-clasificacion/14o-proceso-de-clasificacion-de-especies-2017-2018/listado-de-especies-y-fichas-finales-14o-proceso-rce/
- Tagua común (Fulica armillata), queltehue (Vanellus chilensis), loica (Leistes loyca, antes Sturnella loyca) y martín pescador grande (Megaceryle torquata, antes Ceryle torquata): no aparecen en las listas finales de los procesos 11º a 21º que publica el sitio del Ministerio, y la búsqueda por nombre científico no las encuentra. Su categoría de la ficha, Preocupación Menor (LC), no se pudo confirmar ni contradecir con esa fuente. No se cambió.
- Listado oficial completo revisado el 2026-12-08: "Listado de Especies Clasificadas desde el 1º al 20º Proceso de Clasificación RCE", archivo NominaDeEspecies_SegunEstadoConservacion-Chile_actualizado_20mProcesoRCE_20octubre2026.xlsx, enlazado desde la portada de clasificacionespecies.mma.gob.cl. Incluye también las categorías del Reglamento de la Ley de Caza. Las cuatro especies no aparecen, ni por nombre científico ni por sinónimo ni por nombre común, así que en Chile no tienen categoría oficial. En el mismo archivo el cisne de cuello negro figura LC (16º proceso, DS 16/2020 MMA) y el chucao LC (14º proceso, DS 79/2018 MMA), igual que arriba.
- Para esas cuatro se usa la categoría global de la Lista Roja de la IUCN. El buscador de iucnredlist.org pide iniciar sesión, por eso se leyó la ficha de BirdLife International, que es la autoridad de la Lista Roja para las aves (datazone.birdlife.org, consultado el 2026-12-08):
  - Tagua común, Fulica armillata: Preocupación Menor (LC), evaluación 2024. https://datazone.birdlife.org/species/factsheet/red-gartered-coot-fulica-armillata
  - Queltehue, Vanellus chilensis: Preocupación Menor (LC), evaluación 2020. https://datazone.birdlife.org/species/factsheet/southern-lapwing-vanellus-chilensis
  - Loica, Leistes loyca: Preocupación Menor (LC), evaluación 2018. https://datazone.birdlife.org/species/factsheet/long-tailed-meadowlark-leistes-loyca
  - Martín pescador grande, Megaceryle torquata: Preocupación Menor (LC), evaluación 2020. https://datazone.birdlife.org/species/factsheet/ringed-kingfisher-megaceryle-torquata
- Las seis fichas dicen Preocupación Menor (LC) en la semilla, la base y los datos de demostración, y coinciden con estas fuentes. No hubo que cambiar nada. En las cuatro especies sin clasificación nacional la categoría es la global de la IUCN y no una oficial de Chile.

## Versión para NVIDIA Jetson
- El programa elige solo la plataforma (`backend/plataforma.py`). En Windows todo sigue igual. En Linux cambian la carpeta de datos (`~/.local/share/dexservatorio`), cómo el supervisor ata al servidor (`PR_SET_PDEATHSIG` en vez del grupo de procesos de Windows), el navegador del quiosco (Chromium en vez de Edge) y cómo se guarda el origen de la cámara (archivo privado con permisos 600 en vez de DPAPI).
- En el Jetson se usa `requirements-jetson.txt`, con cuatro versiones más antiguas porque las de `requirements.txt` piden Python 3.11, y torch y torchvision de ruedas para JetPack. Se eligieron por defecto las de la guía de Ultralytics para JetPack 6.1 (torch 2.10.0 y torchvision 0.25.0), porque NVIDIA publica torch pero no torchvision para esa versión.
- El motor de TensorRT se crea en el propio Jetson y se usa solo si existe (`DEXSERVATORIO_TENSORRT=auto`). En Windows se sigue usando el `.pt`.
- El origen de la cámara en Linux va en un archivo privado y no en el llavero del sistema, porque el llavero necesita que alguien escriba la contraseña al iniciar sesión y el quiosco arranca solo.
- Nada de esto se probó en un Jetson real. Lo que falta probar y los riesgos están en `docs/jetson.md`.

## Página de estadísticas
- Página aparte en `/estadisticas`, servida por el mismo FastAPI, para el personal del Centro. La interfaz del visitante no la enlaza y no cambió.
- Solo lectura: cada consulta abre la base con `mode=ro` y `PRAGMA query_only = ON`, y el módulo `backend/db/estadisticas.py` solo tiene consultas SELECT. Si la base no se puede leer, responde 503 sin mostrar la ruta.
- Acceso: por defecto solo desde el mismo equipo (127.0.0.1 o ::1), y cualquier otra dirección recibe 403. Para la red local hacen falta dos variables, `DEXSERVATORIO_ESTADISTICAS_RED=1` y `DEXSERVATORIO_RED=1`. Así abrir el video a la red con `iniciar_red.bat` no abre también los registros. El filtro cubre la página, el JSON, el CSV y el archivo `estadisticas.html` de la carpeta compilada.
- Las horas se guardan en UTC y se muestran en la hora local del equipo. En el contenedor del Jetson se monta `/etc/localtime` de solo lectura para eso.
- Gráficos de los últimos 30 días y tabla de los últimos 50. Los días sin datos aparecen con barra en cero. Los gráficos son SVG propios, sin librerías, para no agregar dependencias ni nada externo.
- El CSV lleva separador `;`, coma decimal y UTF-8 con BOM, para que Excel en español lo abra bien con doble clic. Incluye la confianza en porcentaje porque es para el personal. La pantalla del visitante sigue sin mostrarla.
- En un empate de especie más vista gana la primera del catálogo, para que el resultado no cambie entre consultas.

## Paquetes listos para cualquier PC
- Instalador que elige GPU o CPU: `instalar_requisitos.bat` decide con `scripts.preparar_instalacion`, que lee en `nvidia-smi` la versión de CUDA que admite el controlador y la compara con la etiqueta de `requirements.txt` (`+cu126`). Con 12.6 o más instala PyTorch para GPU y si no, para CPU, diciendo por qué en una línea. Antes, el paquete siempre instalaba la versión CPU y en un PC con GPU NVIDIA el programa quedaba en CPU sin avisar.
- La lógica va en Python y no en el .bat, para probarla con funciones falsas y con un `nvidia-smi` falso en el PATH. Usa solo la biblioteca estándar y corre con el Python del sistema antes de que exista `.venv`.
- Los controladores nuevos muestran `CUDA UMD Version` en vez de `CUDA Version`. Se leen las dos formas. Se vio en este PC con el controlador 616.92.
- `instalar_requisitos_cpu.bat` queda como atajo de `instalar_requisitos.bat /cpu`, para no cambiar los pasos ya conocidos.
- Antes de crear o descargar nada se revisa que el `.venv` existente funcione (antes se reutilizaba y el error se culpaba a internet) y que respondan pypi.org y el índice de PyTorch (antes pip reintentaba y fallaba tarde). El instalador no borra un `.venv` ajeno, solo dice qué hacer.
- Con GPU, al terminar se prueba una operación real en la tarjeta, porque `torch.cuda.is_available()` puede ser verdadero con una GPU que esta versión de PyTorch ya no soporta.
- Arranque que explica las fallas: `iniciar_demo.bat` revisa el puerto con `scripts.revisar_arranque` antes de levantar el supervisor. Distingue tres casos, libre, ocupado por este programa (lo reconoce por las claves de `/api/salud`) y ocupado por otro, que nombra con su PID usando psutil, ya incluido en `requirements.txt`. Antes, `curl -s` daba por bueno cualquier servidor en el puerto, porque sin `-f` no falla con un 404.
- Si el servidor no responde a tiempo, el arranque muestra la última causa que encuentra en `supervisor.log` (la línea `No se puede iniciar el servidor`, una excepción de Python o el puerto ocupado, que se traduce) y cierra el supervisor con `detener_demo.bat`. Antes quedaba reintentando en segundo plano y el mensaje solo decía revisar el log.
- Probado aquí el arranque con el puerto ocupado por otro programa y con una base que no es SQLite: se detuvo con `Causa: DatabaseError: file is not a database`, la ruta del log y sin procesos del proyecto al final.
- Lo mismo en Linux: `iniciar_demo.sh` usa `scripts.revisar_arranque` igual que el `.bat`, y `instalar_requisitos_jetson.sh` revisa el `.venv` y la conexión con `scripts.preparar_instalacion --revisar-entorno` antes de crear o descargar nada. `iniciar_jetson.sh` (Docker) no se tocó.
- La revisión de internet cuenta como conectado un sitio que responde con un error HTTP o con un certificado que el sistema no completa. Se vio que github.com a veces falla la verificación con el almacén de certificados de Windows, mientras pip, que trae los suyos, descarga sin problema. Solo cuenta como sin internet no poder conectarse. A un sitio de descarga se le pide solo la raíz, porque urllib convierte en GET una petición HEAD redirigida y bajaría la rueda completa.
- Los `.sh` se probaron en Git Bash con una copia mínima del paquete y un `.venv/bin/python` que llama al Python de las pruebas: el puerto ocupado por otro programa y un `.venv` de otro equipo.
- Linux en un PC x86_64 solo con CPU: `instalar_requisitos_linux.sh` reutiliza `scripts.preparar_instalacion --forzar cpu` y `requirements.txt`, sin otra lista de versiones. El paquete para Linux ahora lleva `requirements.txt` para esto. El programa ya distinguía el Jetson por `/etc/nv_tegra_release`, así que en un PC usa el modelo `.pt` en CPU sin cambios en el código. Docker, systemd, el quiosco y el instalador del Jetson no se tocaron.
- El instalador de Linux se probó en Git Bash con comandos falsos (`uname`, `python3.12`): `--probar`, un Jetson, un Python que no sirve y una opción desconocida. La instalación y el arranque reales en Linux quedan para la máquina virtual Ubuntu (ver "Linux en un PC" en `docs/instalacion.md`).
- Corrección: desde que `preparar_instalacion` escribe también `plan.sh`, `instalar_requisitos.bat` no lo borraba y la carpeta temporal `%TEMP%\dexservatorio_instalacion_*` quedaba con ese archivo, porque `rd` no borra una carpeta con contenido. Ahora `:cleanup` lo borra, y una prueba compara los archivos que escribe el módulo con los que borra el `.bat` y otra ejecuta ese bloque y revisa que la carpeta desaparezca.
- Limpieza: `limpiar_demo.bat` borra de forma definitiva, sin papelera, lo que es solo de este programa (carpeta de datos, temporales del instalador y caché de PyTorch en `%TEMP%`) y pide escribir `SI`. La caché de pip es opcional con no por defecto, porque es de todos los proyectos. La caché de CUDA, las reglas del firewall y las tareas solo se avisan: son compartidas o necesitan administrador, y una regla del firewall es una configuración de seguridad.
- La lista salió de correr la demostración completa con un perfil vacío: aparecieron la carpeta de datos, `%APPDATA%\NVIDIA\ComputeCache` y `%TEMP%\torchinductor_<usuario>`. No aparecieron `%APPDATA%\Ultralytics` ni `.matplotlib`.
- La consulta del firewall se filtra por programa (`Get-NetFirewallApplicationFilter -Program`). Recorrer todas las reglas tardaba más de 2 minutos en este PC.
- Instancia única: antes, un doble clic en `iniciar_demo.bat` dejaba un segundo supervisor. Su servidor cargaba el modelo, fallaba con el puerto ocupado (código 3) y se reintentaba para siempre cada 5 a 60 s. Se vio con dos arranques seguidos: 4 reinicios en unos 2 minutos. Ahora el supervisor toma un bloqueo con su PID (`backend/instancia.py`, creado con `O_EXCL` para que dos arranques simultáneos no lo tomen los dos) y un segundo supervisor sale sin hacer nada. El PID se valida con psutil por la línea de comandos, porque Windows reutiliza los PID.
- `/cpu` sobre un PyTorch con CUDA: la versión CPU se pedía como `torch==2.14.1`, y pip da por cumplido ese requisito con un `2.14.1+cu126` ya instalado (las versiones con etiqueta local cumplen la versión sin etiqueta). Así, `instalar_requisitos.bat /cpu`, que es lo que sugiere el instalador si la GPU falla, dejaba el PyTorch con CUDA. Ahora se pide con la etiqueta, `torch==2.14.1+cpu` y `torchvision==0.29.1+cpu`, que existen en el índice de CPU para Windows y para Linux x86_64 con Python 3.12 (revisado el 2026-12-09 en la página del índice, sin descargar). Con `pip install --dry-run --no-index` sobre el `.venv` con CUDA, la versión sin etiqueta sale como ya instalada y la versión `+cpu` no, es decir, pip la reinstalaría.
- Base en modo WAL: antes la base usaba el diario clásico. Con una lectura abierta, por ejemplo la página de estadísticas, el registro de un avistamiento esperaba 5 s (el valor por defecto de sqlite3) con la inferencia congelada, fallaba con `database is locked` y dejaba la inserción pendiente, así que el intento siguiente guardaba dos filas de la misma especie en el mismo segundo. Ahora `connect` activa `PRAGMA journal_mode = WAL`, con el que las lecturas no bloquean la escritura, y usa una espera de 0,5 s (`DB_BUSY_TIMEOUT_SECONDS`). `record` hace `rollback` si la inserción o la confirmación fallan, y solo entonces la ventana de 5 minutos no avanza.
- Si el registrador lanza un error, el pipeline lo cierra y abre uno nuevo en el cuadro siguiente, porque una conexión rota no se arregla sola. El mensaje del log sigue limitado a uno cada 10 s.
- Lo que se revisó de WAL: la página de estadísticas sigue leyendo con `mode=ro` y `query_only`, con el registrador abierto y sin él. Una conexión de solo lectura deja `-wal` y `-shm` vacíos que no puede borrar, y la siguiente conexión de escritura los quita. La base limpia que crea `cargar_semilla` y la de los dos paquetes quedan sin `-wal` ni `-shm`: para eso `empaquetar_linux` ahora cierra su conexión (`with sqlite3.connect` solo confirma y no cierra). Hoy la app hace sus propios respaldos de la base, ver «Respaldo automático de la base» y «Copia periódica y copia al cerrar». Una copia hecha a mano con el programa corriendo debe incluir `-wal`, o hacerse con el programa cerrado. `limpiar_demo` conserva la subcarpeta `respaldos` y borra el resto de la carpeta de datos. En el Jetson, `iniciar_jetson.sh` monta `data` con escritura, así que SQLite puede crear `-wal` y `-shm` junto a la base. Eso no se pudo probar sin un Jetson.
- Página de estadísticas desde la red: Windows no distingue mayúsculas e ignora los puntos y espacios finales de un nombre de archivo, así que `/ESTADISTICAS.HTML`, `/estadisticas.html.` o `/estadisticas.html%20` entregaban la página a otro equipo (los datos seguían protegidos). Ahora el nombre se compara normalizado, con `casefold()` y sin puntos ni espacios finales, después de decodificar la URL.
- `uvicorn.run` con `proxy_headers=False`: no hay ningún proxy delante del servidor. Con el valor por defecto, uvicorn acepta `X-Forwarded-For` de `127.0.0.1` y `::1`, y basta definir `FORWARDED_ALLOW_IPS=*` en el equipo para que cualquiera pueda cambiar su IP aparente, que es lo que revisa la página de estadísticas. Probado con un uvicorn real: una consulta local con `X-Forwarded-For: 10.0.0.9` antes se veía como 10.0.0.9 y ahora como 127.0.0.1.
- Probado aquí: la decisión con el `nvidia-smi` real (RTX 4060, CUDA 13.4) y con uno falso (CUDA 11.8), el caso sin internet simulado con `HTTPS_PROXY` hacia un puerto cerrado y un `.venv` roto, en una carpeta con espacios y tildes. La instalación real con GPU no se repitió, la cubre el `.venv` de este PC.

## Cambios pedidos tras la predefensa
- Se quitó de la ficha la etiqueta `[>> OBJETIVO ELEGIDO <<]`, a pedido del profesor. La ficha empieza ahora por el nombre común. Como el tope de escritura sigue igual, cada letra va un poco más lenta (unos 10 ms en nombres y campos y unos 4 ms en la descripción) y la ficha termina de escribirse a los 3,4 s, como antes.

- Ficha en dos paneles, a pedido del profesor: el video a la izquierda y la ficha fija a la derecha, sin taparlo. Se borraron `lado.js` y `useLadoFicha.js`, que movían la ficha al lado contrario del ave. El video pasó de `object-fit: cover` a `contain` para no recortar las aves de los bordes en una columna más angosta que 16:9. Los tamaños de letra crecen con la altura de la pantalla: en 1366x768 el nombre común mide 46 px y los datos 19 px, y en 1920x1080 64,8 px y 27 px. En la primera prueba a 1366x768 la descripción quedaba cortada (necesitaba 151 px y tenía 102), porque la miniatura se quedaba con el alto. Ahora la miniatura solo usa lo que sobra.
- Con esa medida, la descripción más larga de la semilla (197 caracteres) cabe justo a 1366x768. Por eso el largo máximo de la descripción en el panel de administración se fija en 300 caracteres y no en 600 como se planeó.
- Panel de administración en `/admin`, a pedido del profesor. Solo desde el mismo equipo y sin la excepción de red de las estadísticas, porque escribe. Contra otra página abierta en el navegador del quiosco revisa `Host` y `Origin` y exige la cabecera `X-Dexservatorio-Admin` y JSON, que un sitio ajeno no puede enviar sin permiso del servidor (no hay CORS).
- La conexión del panel usa un autorizador de SQLite que solo permite leer y hacer `UPDATE` en `especie`. Cualquier escritura en `avistamiento_log`, o un `INSERT` o `DELETE` en `especie`, falla. Así el panel no puede tocar los avistamientos ni agregar o borrar especies, aunque haya un error en el código. Guarda con la base en WAL y una espera de 0,5 s. En las pruebas, un guardado con una lectura abierta tardó menos de 1 s y el registro siguió después.
- Persistencia: reiniciar no borra nada, porque el arranque no recarga la semilla. Pero `cargar_semilla` hace upsert y cada paquete crea su base desde la semilla. Por eso, al guardar, el servidor reescribe `data/semilla_especies.json` desde la base de forma atómica (archivo temporal y `os.replace`), con el mismo formato (`indent=2`, sin escapar tildes). Los paquetes salen de `git archive`, así que llevan la semilla original del repositorio y no ediciones de prueba. En el Jetson, `data` se monta con escritura y la semilla se puede reescribir.
- Sin cambio de fotos: no existe ese campo, la miniatura sale del video en memoria (RNF-02), y subir fotos exigiría guardar imágenes en disco, que las reglas del proyecto no permiten, además de registrar su licencia.
- Probado en el navegador sobre una copia del proyecto con base copiada: el nombre vacío se marca y no se envía, un cambio guardado aparece en la ficha del quiosco sin reiniciar, y una descripción de 300 caracteres se lee completa en 1366x768 (la miniatura baja a 108 px). En esa prueba apareció un error: al escribir, el error vacío que devolvía el servidor tapaba el aviso de la página. Se corrigió y quedó con su prueba.
- Ajuste visual de los dos paneles: margen alrededor de la pantalla, el video y la ficha como tarjetas con borde, el video en su propio marco negro y una línea celeste de al menos 3 px entre los dos. El celeste es el acento de los bordes y etiquetas de la ficha. El amarillo se dejó para el ave confirmada, para que no compitan. El margen le quitó 25 px de alto a la ficha en 1366x768: las 6 fichas y una descripción de 300 caracteres siguen entrando, con la miniatura casi en su mínimo, sin tocar la letra. Al medir apareció un detalle: en la transición, el mensaje sin aves y la ficha que se iba se veían encima por un momento. Ahora el mensaje espera a que la ficha termine de irse.
- Ficha más angosta: pasó de un tercio del ancho a cerca del 27% (518 px en 1080p y 369 px en 768p), y el video ganó ese espacio (1335 px de ancho en 1080p, antes 1200). Con el ancho nuevo, a 6vh un nombre de tres palabras quedaba en 3 líneas en 1366x768 y cortaba la descripción, así que el nombre común bajó a 5vh. Los datos se mantienen en 27 px a 1080p.
- Límite de la descripción en el panel de administración: con la ficha al 27%, 300 caracteres no entran ni a 1366x768 ni a 1920x1080, aunque la miniatura quede en su mínimo. A 1366x768 entran 211 caracteres en el peor caso (el queltehue). Por eso el máximo bajó a 200 en lugar de achicar más la letra. Las descripciones de la semilla llegan a 197 caracteres y caben todas.
- Color del recuadro: pasó del amarillo (#ffeb3b) al cian de los acentos de la ficha (#8ee8ff, el mismo `--accent` del separador), para que la pantalla tenga una sola paleta. El color quedó en un solo lugar, `BOX_COLOR` en `frontend/src/recuadro.js`, y de ahí salen el recuadro confirmado, su brillo, el destello al confirmar y el trazo hasta la ficha. Una prueba revisa que sea igual a `--accent`. El grosor (3 px) y las esquinas redondeadas no cambiaron. La punta del trazo sigue en #fffbe0, casi blanco.
- Revisado a 1920x1080 con el video de la demo: sobre el cisne, la tagua, el queltehue y la escena final con las 6 especies (incluido el chucao) se lee bien. Donde peor se ve es sobre el cielo claro de la loica y el fondo gris claro del martín pescador, porque el cian se confunde con el cielo. Por eso se agregó un borde oscuro de 1 px a cada lado del trazo (opacidad 0,85). Con él el recuadro se lee en los dos casos, sin brillo extra.
- Contador de FPS en la interfaz: muestra los cuadros por segundo que procesa el detector, promedio móvil del último segundo (`FPS_WINDOW_SECONDS` en settings.py). Antes era el promedio de los últimos 30 cuadros. El dato va en `fps_informativo` de `/api/aves` y no en `/api/salud` ni en el canal de seguimiento, porque la página ya lo consulta cada segundo y no hay que tocar el SSE. Visible por defecto, la tecla F lo oculta y `?fps=0` lo deja oculto desde el inicio. Sigue siendo un dato de diagnóstico.
- Variable `DEXSERVATORIO_SIN_LIMITE`: con valor 1, un archivo de video se lee lo más rápido posible, sin esperar su velocidad original, para medir cuántos cuadros alcanza a procesar el detector. Está apagada por defecto, deja un aviso en el log y no aparece en ningún .bat, .sh ni archivo de los paquetes. Una prueba lo revisa. Con una cámara no cambia nada, porque la cámara ya entrega los cuadros a su ritmo.
- Recuadro solo sobre el ave de la ficha: antes se encuadraban todas las aves seguidas. Ahora, con una ficha abierta, solo las de esa especie, todos sus individuos, y el recuadro cambia junto con el carrusel. El filtro está en la interfaz y no en el servidor, porque el carrusel vive en React y así el recuadro y la ficha cambian en el mismo render. El servidor sigue enviando todas las pistas y registrando todas las aves. Sin ficha se dibuja todo como antes, para no perder el análisis en blanco ni la secuencia de confirmación que abre la primera ficha. Medido con el video de la demo, en la escena con las 6 especies: 6 pistas confirmadas y un solo recuadro, y el recuadro y la miniatura de la ficha cambian en el mismo cuadro de animación.
- Ficha para niños pequeños (versión 4 aprobada): habla el ave, con frases cortas, sin términos técnicos y con 45 palabras visibles como máximo por ficha. Solo cambiaron 4 campos de la semilla y de la base: `estado_conservacion`, `alimentacion`, `habitat` y `descripcion`. El nombre común, el científico y la familia quedaron iguales, y la familia ya no se muestra en la ficha.
- El estado de las 6 especies dice «Por ahora no estoy en peligro», que es la forma simple de Preocupación Menor (LC). Se pierden la sigla y que es la categoría global de la IUCN y no una oficial de Chile. Ese matiz queda anotado aquí.
- Dos textos con ajuste del equipo: en el martín pescador «¡Peces, ranas y cangrejos!», que reemplaza «peces, anfibios y crustáceos» con ejemplos elegidos por el equipo, y en la loica se mantiene que el pecho es más vivo en el macho.
- La base se respaldó antes del cambio. Los textos se escribieron en la base y la semilla se reescribió con la misma función del panel de administración, así quedan en el mismo formato. El panel sigue editando los 7 campos.
- La entrada de la ficha no cambió: el barrido, la escritura letra por letra y la red de seguridad son los mismos. Cambió el orden de lo que se escribe, que ahora es el de la ficha de arriba hacia abajo, y el nombre científico va al final.
- Escena de la demostración con movimiento (a prueba, no es la predeterminada): `demo_aves_v2.mp4` es un video ya armado, y su escena final se hizo con 6 recortes en PNG con transparencia sobre la foto de un humedal (`data/videos/fuentes`). El script que la armó no se encontró. Se escribió uno nuevo, fuera del repositorio porque necesita esos recursos, que no van a Git, y genera aparte `demo_aves_movimiento.mp4` sin tocar `demo_aves_v2.mp4`.
- En el video nuevo los cinco clips son los mismos cuadros de `demo_aves_v2.mp4`, y solo cambia la escena final.
  - Mismo fondo, medido sobre el video actual: escala, desplazamiento lento y desenfoque.
  - Las aves entran de a una en el mismo orden y casi en el mismo momento.
  - El cisne y la tagua recorren el agua sin cruzarse, con 90 px o más entre ellos. En el agua no hay alto suficiente para que una pase por detrás de la otra sin taparla.
  - Por turnos al azar, camina un ave hasta un punto del espacio que le dejan sus vecinas quietas, o las dos de los extremos a la vez, o la banda entera se corre hacia un lado sin cambiar la distancia entre ellas.
  - En el suelo, el queltehue, la loica y el chucao además intercambian lugares cruzándose. La más alta de las dos pasa por detrás, 10% más chica y más arriba, lo justo para que su borde de abajo quede sobre la cabeza de la de adelante sin que la suya entre en la franja del agua. El chucao sube 154 px y pasa entero sobre la loica. El queltehue sube 128 px, el máximo, y la de adelante le tapa parte de las patas. La profundidad sube y baja en el primer y el último 20% del cruce, antes y después de que se toquen.
  - Un primer intento con el ave de atrás 90 px más arriba y la que iba a la izquierda siempre por detrás dejó un recuadro casi dentro del otro (95%). El chucao perdió su pista 2,2 s y se partió en 2. Con la regla actual el peor caso es 36%, y el chucao queda a lo más 0,9 s sin verse, menos que los 2 s que aguanta el seguimiento.
  - Cada tramo tiene su propia velocidad, entre 0,55 y 1,5 veces la del ave. A veces se detienen a mitad de camino o miran hacia atrás mientras esperan, y las pausas tienen largos distintos.
  - Con los cruces, las aves del suelo recorren entre 69 y 72% del ancho (sin cruces eran 23 a 27%).
  - El martín pescador planea sin aleteo entre posaderos: los arbustos de la orilla derecha y distintos puntos de la orilla del fondo, a lo ancho de la pantalla (63% del ancho). Por la orilla del fondo va siempre por arriba de las aves de agua, y entre el arbusto y la orilla sube o baja en vertical a la derecha del agua, así que nunca las tapa.
  - Entre varias semillas de los recorridos se eligió la 44, con 5 cruces y la que más hace recorrer al ave del suelo que menos se mueve.
  - Se probó que las aves intercambiaran lugares, pasando una por detrás de otra, y se descartó. Al cruzarse, una tapa a la otra y el seguimiento de la app se confunde: el chucao quedó con su recuadro sobre el queltehue 1124 cuadros, el queltehue perdió su pista 1188 cuadros y la tagua y la loica se partieron en 3 pistas cada una. En la demostración eso se vería como una ficha que encuadra al ave equivocada.
  - Solo hay traslación y un leve balanceo, sin aleteo, y el recorte se voltea al cambiar de dirección.
  - Las aves miden el 80% de su tamaño en `demo_aves_v2.mp4`. Así la más chica, el queltehue mientras pasa por detrás, mide 12,9% del ancho del cuadro según el modelo, sobre el 12% pedido.
- Validado con el detector y el seguimiento de la app (umbral 0,70):
  - Cada especie mantiene una sola pista, sin especie equivocada. Las bajas bajo el umbral duran a lo más 0,6 s (el cisne cerca del segundo 34, sin cruzarse con nadie, y el chucao en sus cruces), menos que los 2 s que aguanta el seguimiento. La confianza promedio está entre 0,93 y 0,95.
  - Cada una se confirma 2,0 s después de su primera detección, con una sola pista y sin especies equivocadas.
  - Los recuadros solo se tocan durante los cruces del suelo, con a lo más 36% del recuadro más chico cubierto.
  - En el programa corriendo, el recuadro sigue al ave de la ficha con una diferencia máxima de 15 px.
- `DEXSERVATORIO_DEMO_ESCENA` elige el video. Cuando se agregó, el predeterminado era `actual`. Hoy es `desfile` (`DEMO_SCENE_DEFAULT` en `config/settings.py`), y `actual` y `movimiento` siguen disponibles. La lee `scripts/video_demo.py` desde `config/settings.py`, y la usan `iniciar_demo.bat` y `iniciar_demo.sh`.

## Modo desfile
- Con 2 o más aves a la vista, la ficha deja de cambiar de golpe y pasa a un desfile: una ave por turno, con su recuadro, el trazo hasta la ficha, la entrada de siempre y una salida corta de 300 ms antes de la siguiente, más un indicador «2 de 5». Motivo: en la escena final de la demostración, con 5 o 6 aves, el cambio de golpe no dejaba ver cuál era cuál.
- Todo es interfaz. No cambió el servidor ni la API. La lógica está en `frontend/src/desfile.js`, pura y probada con Vitest, aparte de `carousel.js`, que sigue igual y se usa con 0 o 1 ave. Así el caso de una sola ave queda exactamente como antes.
- Orden de llegada: `/api/aves` no trae la hora de confirmación, así que se usa el momento en que el ave aparece por primera vez en la lista que recibe la página. Es casi el mismo, porque la página pide la lista en cuanto el recuadro confirma un ave.
- El trazo de cada turno reutiliza la secuencia de confirmación. La regla de la ficha que espera el trazo (`nextEntry` en `ficha.js`) ahora también acepta una secuencia marcada como del desfile, solo para la especie a la que apunta, así un trazo que sobró no se usa con otra ave.
- Tiempo por ave, en la primera versión: `rotation_seconds`, con un mínimo de 4570 ms (llegada del trazo, barrido, escritura y cursor final), y nunca se cambia a medio escribir. Esa versión fue reemplazada por el segundo ajuste, más abajo: 6 s por ave desde que llega el trazo, unos 6,8 s por turno, y un resumen de 30 s. El resumen también se retiró después (ver «Resumen del desfile retirado»).
- Al probarlo apareció un error: al encenderse o apagarse el desfile, la ficha que se estaba escribiendo saltaba a completa. Al agregar o quitar el indicador del panel, el navegador reinicia la animación del paisaje de la foto, y la red de seguridad de la escritura tomaba esa cancelación como si fueran las letras. Se corrigió en las dos partes: la red de seguridad ignora el paisaje, que es decorativo, y el indicador queda siempre en la página y solo se oculta. Medido después: al encender y apagar el desfile a mitad de la escritura no hubo cancelaciones y la ficha terminó de escribirse a los 3,57 s, como siempre.
- El modo demostración sin servidor tiene `?desfile=N` (de 2 a 6) para revisar el desfile con N pistas confirmadas. Sin el parámetro no cambia.
- `demo_aves_movimiento.mp4`, tal como está hoy en `data/videos`, dura 109 s y muestra una ave a la vez. No tiene la escena con las 6 especies que se describe en «Cambios pedidos tras la predefensa», así que el desfile no se pudo probar con la escena con movimiento. Hay que revisar ese video.
- Segundo ajuste, pedido tras verlo en la demostración: cada ave dura 6 s desde que llega el trazo (`PARADE_DWELL_MS`) en lugar de `rotation_seconds`, y al terminar una vuelta viene un resumen de 30 s (`PARADE_SUMMARY_MS`) con todas las aves en una grilla y los recuadros sobre todas en el video, como antes de filtrar el recuadro por la ficha. Motivo: con 10 s por ave la vuelta de 6 aves duraba unos 62 s y en la escena final alcanzaban a salir 4 o 5 aves.
- Medido con el programa real y `demo_aves_v2.mp4`: cada turno dura unos 6,8 s, las 6 aves pasaron en 39 s y el resumen se vio 24 s, hasta que las aves salieron del cuadro y volvió la ficha de una sola ave. Con el video actual el resumen no alcanza los 30 s. Ese resumen se retiró el 2026-12-20 (ver «Resumen del desfile retirado»).

## Paleta del parque Angostura
- La ficha, el recuadro, el destello, el trazo y la línea entre los paneles pasan a la paleta del parque. El acento es el turquesa de marca #00b6dd (`--accent` y `BOX_COLOR`, una prueba revisa que coincidan). Los colores quedan como variables al inicio de `.screen` en `index.css`.
- El texto blanco sobre #00b6dd da 2,4:1 y no cumple WCAG, así que sobre turquesa, celeste y verde el texto va en #272626 (6,3:1 a 7,6:1). El nombre común y el mensaje sin aves van en blanco sobre #003b62 (11,7:1). Fondo del panel de blanco a #f4f5f7, tarjetas en #61ce70, #6ec1e4 y #00b6dd, dato curioso en #f4f5f7 con borde #005994 y nombre científico en #69727d (4,9:1).
- El paisaje y los íconos se acercaron a la paleta y guardan algo de color propio (pescado, nido, flores).
- Revisado con el programa real en 1920x1080 con las 6 fichas: nada se sale del panel por abajo. Falta revisar las capturas en 1366x768 y una marca de la revisión automática (3 elementos fuera del panel en 1920x1080) que no alcancé a identificar.

## Mensaje sin aves mientras se confirma un ave
- Antes, al confirmarse un ave el mensaje «Observa el humedal» se ocultaba al instante y la ficha recién entraba cuando llegaba el trazo, así que el panel quedaba vacío unos 0,5 s (medido con el programa real). Ahora el mensaje sigue a la vista mientras la ficha espera el trazo y se oculta cuando la ficha entra.
- En el cambio de ave del desfile se dejó como estaba, con unos 0,6 s de fundido entre una ficha y otra. Mostrar «Observa el humedal» en ese momento contradiría lo que se ve, porque hay varias aves a la vista.
- Desfile con movimiento reducido, revisado con Chrome emulando prefers-reduced-motion: no hay trazo ni escritura, la ficha sale y entra con un fundido de 0,3 s sin desplazamiento, cada ave dura unos 6,4 s, el resumen dura 30 s y después el desfile vuelve a la primera ave. El resumen se retiró después.

## Conexiones colgadas y panel vacío
- Origen: en una medición con Chrome sin ventana el panel quedó cerca de 2 minutos sin ficha y sin «Observa el humedal». No se reprodujo en 7 minutos con el programa real ni con fallas simuladas. Lo más probable es que ese navegador haya pausado la página, pero esa medición no registraba cuadros ni pedidos y no se pudo comprobar.
- Problema real encontrado al investigarlo: el pedido a `/api/aves` no tenía tiempo máximo. Con un proxy local se simuló una conexión que queda abierta sin enviar datos y la pantalla quedó congelada los 30 s de la falla con la ficha anterior, sin aviso, aunque el ave ya se había ido del video. Con la conexión cortada sí funcionaba: «Sin conexión» al instante y «Observa el humedal» a los 5,6 s.
- Arreglo (`frontend/src/conexion.js`): tiempo máximo de 2,5 s por pedido, un pedido a la vez y «Sin conexión» decidido por tiempo, a los 5 s sin respuesta buena, en lugar de contar 5 errores. Al recuperarse se reabren el video y el seguimiento. Se agrega una vigilancia que vuelve a «Observa el humedal» si el panel pasa 10 s sin ficha ni mensaje.
- Medido después con la misma simulación de 30 s:
  - Cuelgue: «Sin conexión» a los 5,7 s y «Observa el humedal» a los 6,1 s. Al volver la conexión, el recuadro a los 0,1 s y la ficha a los 0,8 s.
  - Corte: «Sin conexión» a los 5,0 s y «Observa el humedal» a los 5,6 s. Antes el aviso salía al instante, ahora espera los 5 s acordados. Al volver, ficha y recuadro con la primera respuesta.
- Recuadro al reconectar: se vuelve a dibujar desde cero, sin el suavizado anterior, en una décima de segundo. Los huecos cortos del recuadro que se ven en el video son anteriores al arreglo: en 120 s sobre el mismo video, `main` tuvo 17 cambios entre con y sin recuadro y la rama 13, con los mismos huecos largos (1,4 s y 2,8 s).
- Falsos «Sin conexión» con el equipo cargado: ninguno. Con la detección en GPU y los 16 hilos ocupados al 100% (24 a 28 FPS), las respuestas de `/api/aves` tuvieron mediana de 4 ms y máximo de 40 ms (255 pedidos). Con la detección en CPU (`CUDA_VISIBLE_DEVICES=-1`, unos 16,5 FPS sin carga), los 16 hilos ocupados y el navegador frenado 6 veces, la detección bajó a 0 FPS y aun así las respuestas tuvieron mediana de 3 ms y máximo de 56 ms (180 pedidos, 0 fallidos). Muy lejos del segundo, así que 2,5 s se mantiene. Prueba más parecida a un notebook, sin frenar el navegador: detección en CPU con 9 hilos ocupados (CPU al 100%, detección entre 3,1 y 9,8 FPS) durante 5 minutos. 385 pedidos, 0 fallidos, mediana 3 ms y máximo 21 ms, sin ningún aviso de «Sin conexión».
- Vigilancia de 10 s: con el panel vacío forzado por una hoja de estilo, el panel se volvió a montar a los 9,7 s y a los 10,0 s. En la primera el conteo empezó con un fundido normal justo antes. Límite: si el navegador pausa la página entera, también pausa la vigilancia. Eso se cubre con una sola pestaña a pantalla completa, que es el modo quiosco.
- Pruebas: `conexion.test.js` (19 pruebas, guardadas con el resto de las pruebas de Vitest).

## Respaldo automático de la base
Reemplaza lo anotado en "Base en modo WAL" (la app no hacía respaldos y `limpiar_demo` borraba la carpeta de datos completa).

**Qué se decidió**
- `backend/respaldo.py` copia `dexservatorio.db` y `semilla_especies.json` al iniciar el programa y después de cada guardado bueno en `/admin`. Desde «Copia periódica y copia al cerrar» también copia cada 6 horas mientras el programa corre y al cerrarlo de forma ordenada, las dos solo si la base cambió, en una tercera rotación, `periodica`, de 12 copias.
  - Cada copia es una carpeta con fecha y hora.
  - La base se copia con `Connection.backup` y queda en un solo archivo, sin `-wal`.
  - Se escribe primero como `.tmp`, se verifica (`integrity_check` y que haya especies) y recién ahí se renombra.
- **Rotaciones:** `inicio` y `admin`, de 7 copias cada una, y después una tercera, `periodica`, de 12 (ver «Copia periódica y copia al cerrar»). Al iniciar no se copia si hay una copia de inicio de menos de una hora. La poda se hace solo después de una copia buena.
- **Copia en la red:** opcional, con la variable `DEXSERVATORIO_RESPALDO_RED`.
  - Se envían las copias locales que faltan en la red, se comparan por SHA256 y se podan a las mismas cantidades que en el equipo (7 de inicio, 7 de admin y 12 periódicas).
  - Cada intento tiene 5 s como máximo, en un hilo aparte. Al primer fallo se deja para el respaldo siguiente.
- **Arranque:** la copia empieza en `iniciar_servidor` justo después de `preflight` y corre mientras se carga el modelo. El arranque la espera como máximo 2 s.
- **`/admin`:** lanza el respaldo en segundo plano después de guardar. Un error del respaldo nunca cambia la respuesta.
- **Restauración:** `scripts/restaurar_respaldo.py`. Ver `docs/recuperacion.md`.
- **`limpiar_demo`:** conserva la subcarpeta `respaldos` y borra el resto de la carpeta de datos.
- **Pruebas:** van en `tests/` del repositorio (31 pruebas).

**Por qué**
- Un disco dañado o un equipo cambiado borraban el historial y las fichas editadas.
- La regla de la hora evita llenar la rotación con reinicios del supervisor.
- La rotación aparte de `admin` protege las ediciones de esos reinicios.
- La API de respaldo en línea es la forma segura de copiar una base WAL abierta. Una copia de archivo podía dejar fuera el `-wal`.

**Error encontrado al probar:** `sqlite3.connect` crea una base vacía si la ruta no existe, y una base vacía pasa `integrity_check`. La base de origen ahora se abre con `mode=rw` y la verificación exige la tabla `especie` con datos.

**Prueba real, 2026-12-18**
Se hizo con `iniciar_demo.bat`, una copia de la base de 185 avistamientos, una carpeta de datos aparte y el NAS simulado con la carpeta compartida de Windows `\\localhost\C$\...`.
- **NAS disponible:**
  - Primer arranque: la copia local se verificó en unos 0,9 s desde que partió el servidor y llegó al NAS 0,1 s después. El arranque esperó 0,00 s por la copia y la interfaz respondió a los 6,4 s, igual que en los arranques sin copia.
  - Tres reinicios seguidos: ninguna copia nueva, con el aviso «copia de inicio no necesaria».
  - Un guardado en `/admin`: una copia aparte en `admin`, en el equipo y en el NAS.
- **NAS caído**, con `\\10.255.255.1\nas`, una dirección que no responde:
  - El programa arrancó a los 6,5 s y la pantalla siguió respondiendo.
  - El guardado en `/admin` respondió en 32 ms y su copia local quedó.
  - El envío se cortó a los 5 s, con el aviso de reenvío.
  - Al volver el NAS, el arranque siguiente envió la copia pendiente.
- **Pérdida de la base:**
  - Con el programa encendido, la restauración se negó.
  - Con el programa detenido, se borraron la base y sus `-wal` y `-shm`. La restauración desde el equipo y desde el NAS tardó 1,2 s en cada caso y dejó los 186 avistamientos y la ficha editada.
  - Al arrancar después, `/api/admin/especies` mostró la ficha editada y la base siguió con 186 avistamientos.

**Límites**
- Python no puede detener un hilo colgado. Con un NAS que no responde, el hilo del intento queda vivo hasta que Windows corta la conexión, pero el programa no lo espera.
- Mientras el programa corre hay una copia cada 6 horas y otra al cerrar de forma ordenada (ver «Copia periódica y copia al cerrar»). Se pierden como máximo los avistamientos posteriores a la última copia, unas 6 horas si el programa termina a la fuerza.

## Copia periódica y copia al cerrar
**Qué se decidió**
- **Copia cada 6 horas** (`BACKUP_PERIODIC_SECONDS`) mientras el servidor corre.
  - Usa un hilo de `PeriodicBackup`, que arranca y se detiene en el `lifespan` de FastAPI y usa el mismo candado que las demás copias.
  - Va a la rotación `periodica`, de 12 copias (`BACKUP_PERIODIC_KEEP`), aparte de `inicio` y `admin`, y se envía al NAS con la misma lógica, incluido el reenvío de pendientes.
  - La variable `DEXSERVATORIO_RESPALDO_PERIODO` baja el intervalo, solo para pruebas, con un mínimo de 10 s.
- **Sin cambios no hay copia:** se compara una huella SHA256 de las filas de `especie` y `avistamiento_log`, más la semilla, con la copia más nueva de cualquier rotación. Se calcula leyendo la base, sin copiarla.
- **Copia al cerrar:**
  - Se hace en el `lifespan`, después de detener el pipeline, para que entre el último avistamiento.
  - Va en la rotación `periodica` y sigue la misma regla de «sin cambios no copia».
  - Corre en un hilo con un tope de 3 s (`BACKUP_SHUTDOWN_LIMIT_SECONDS`) para la copia y el envío juntos. Cada intento al NAS usa lo que quede del tope y el candado no se espera más allá de él.
  - Lo que no alcanza a llegar al NAS se envía en el inicio siguiente.
- **Corte de conexiones abiertas:** uvicorn corta las conexiones abiertas (video MJPEG y seguimiento SSE) después de 1 s (`SERVER_GRACEFUL_SHUTDOWN_SECONDS`). Sin ese tope, una pestaña abierta impedía llegar al cierre de la aplicación.
- **Cierre ordenado desde `detener_demo.bat`,** en dos commits aparte para poder revertirlos sin perder la copia periódica:
  - `POST /api/cerrar` solo acepta pedidos con el cliente y la cabecera `Host` en 127.0.0.1, con la cabecera `X-Dexservatorio-Admin` y sin `Origin`. Rechaza `::1`, `localhost`, la IP del equipo en la red local y cualquier página del navegador. La interfaz no la usa, y una prueba lo revisa en los archivos de `frontend`.
  - `iniciar_servidor` usa `uvicorn.Server` en lugar de `uvicorn.run` para poder pedirle la salida. Al cerrar a pedido devuelve el código 10 (`STOP_EXIT_CODE`). Con el puerto ocupado sigue saliendo con 3, igual que antes.
  - El supervisor solo deja de reiniciar con el código 10. Cualquier otro código, incluidos 0, 1, 2 y 3, se reinicia como siempre, y hay pruebas para cada uno. No se cambió nada más del supervisor.
  - `detener_demo.bat` pide el cierre con 2 s de espera para la respuesta, espera hasta 6 s a que termine y después sigue con el `taskkill` de siempre.

**Por qué**
- La copia de inicio con la regla de la hora y la de `/admin` dejaban sin copia los avistamientos de un programa que corre días sin reiniciarse.
- La rotación aparte evita que 4 copias por día desplacen a las de inicio y `/admin`. Con 12 copias quedan unos 3 días de copias periódicas.
- En Windows todos los cierres eran a la fuerza (`taskkill /F` y `psutil.kill`), y el servidor corre con `pythonw`, sin consola ni Ctrl+C. Sin el pedido por HTTP, la copia al cerrar no habría corrido nunca.

**Medición real, 2026-12-19**
Se hizo con `iniciar_demo.bat`, una copia de la base, una carpeta de datos aparte y el NAS simulado con `\\localhost\C$\...`. En cada cierre quedaban abiertos el video y el seguimiento, como con una pestaña. Antes, la misma prueba en `main` con el `detener_demo.bat` anterior.

| Caso | `main` | Esta rama |
|---|---|---|
| Arranque, hasta responder | 6,2 s (16,3 s el primero, en frío) | 6,3 s, con la espera por la copia en 0,00 s |
| `detener_demo.bat`, servidor funcionando | 1,9 a 2,6 s | 3,1 a 3,9 s. La copia al cerrar tardó entre 0,02 y 0,05 s, el resto es el corte de 1 s de las conexiones y la salida ordenada |
| `detener_demo.bat`, servidor colgado (proceso suspendido) | no medido | 4,3 s: el pedido no respondió en 2 s y se cerró a la fuerza |
| `detener_demo.bat`, NAS caído y un avistamiento nuevo | no medido | 5,95 s: la copia local quedó y el envío falló a los 2,4 s, dentro del tope de 3 s. El inicio siguiente, con el NAS de vuelta, envió la copia pendiente |

- En todos los casos no quedó ningún proceso `python.exe` ni `pythonw.exe` del proyecto, revisado con psutil un segundo después de cada cierre.
- Con el intervalo bajado a 15 s, el hilo hizo una copia periódica cada vez que el video de demostración registró un avistamiento, y se la saltó cuando no hubo cambios.
- Cerrar demora entre 1 y 2 s más que antes. El tope del cierre ordenado, 2 s más 6 s, deja el peor caso en unos 9 s, después del cual el `.bat` cierra a la fuerza como antes.

**Anotado y sin cambiar en el supervisor**
- Cuando al supervisor lo detienen (Ctrl+C en una consola o el cierre de la tarea), mata al servidor con `kill_tree` y no le pide un cierre ordenado, así que tampoco hay copia al cerrar en ese caso. Se podría reutilizar `/api/cerrar` antes de `kill_tree`.
- Cuando el servidor deja de responder a la revisión de salud, el supervisor lo mata y lo reinicia sin copia al cerrar. Ahí la copia periódica y la de inicio cubren el hueco.

## Pruebas de vuelta en el repositorio
Deja sin efecto, solo para las pruebas de Windows, lo anotado en "Limpieza para la demostración".

**Qué se decidió**
- **Python:** 32 archivos de prueba y `conftest.py` volvieron a `tests/`, junto a los 3 que ya estaban, con `pytest.ini` y `requirements-dev.txt` en la raíz. También volvió `scripts/verificar_sin_red.py`, porque una prueba lo ejecuta.
- **Interfaz:** las 10 pruebas de Vitest volvieron a su lugar, junto al código que prueban en `frontend/src/`. Importan los módulos con rutas relativas y Vitest corre desde `frontend/`, así que en `tests/` habría que cambiar todas las rutas.
- **Lo que queda fuera:** `test_empaquetar_linux`, `test_origen_linux`, `test_scripts_linux` y `test_tensorrt`, que son de Linux o del Jetson, y `frontend/public`, un video de 38 MB. La carpeta de respaldo de desarrollo se dejó intacta.
- **Correcciones:** se quitó una variable sin usar en `ficha.test.js`, que era el único aviso del lint.

**Por qué**
Para la entrega, cualquiera que clone el repositorio debe poder correr las pruebas sin pedir la carpeta de respaldo, y los cambios a las pruebas quedan registrados en Git.

**Lo que se revisó**
- **Que ninguna prueba escriba en el repositorio:** se guardó el SHA256 de los 214 archivos de la carpeta del proyecto (sin `.venv`, `node_modules`, `.git` ni cachés) antes y después de correr pytest y Vitest. No cambió ninguno, ni la semilla ni la base. Las pruebas que editan fichas o la base trabajan sobre copias en una carpeta temporal. `git status` quedó limpio.
- **Resultado, el 2026-12-19:** 776 pruebas de Python y 254 de Vitest, todas aprobadas, sin omitidas, y el lint sin avisos.
- **`verificar_sin_red`:** con la red bloqueada dentro del proceso, cargó el modelo y analizó 5 cuadros en la GPU con 0 intentos de conexión. No dejó archivos nuevos en el proyecto, imágenes o videos en la carpeta temporal ni carpetas `runs`. Lo único que cambió fue el archivo de ajustes de Ultralytics en `data/ajustes_ultralytics`, que Git ignora y que tiene la sincronización apagada (`sync: false`).
- **Datos sensibles en los 180 archivos versionados y en los 151 commits del historial:**
  - No hay modelos, videos, bases, imágenes, archivos `.bin` ni `origen.txt`, y ningún archivo pasa de 200 KB.
  - Las IPs privadas y las URLs con usuario y clave que aparecen son ejemplos de las pruebas, sobre el dominio reservado `camara.test`.
  - No hay rutas con nombre de usuario.

## Cursor visible al mover el mouse
**Qué se decidió**
- Antes, `index.css` ponía `cursor: none` en toda la página del visitante, y el cursor desaparecía apenas pasaba sobre ella.
- Ahora `cursor.js` lo muestra mientras se mueve y lo oculta tras 3 s quietos (`CURSOR_IDLE_MS`).
  - Al abrir la página parte oculto.
  - Solo cuenta un movimiento si cambió la posición en pantalla.
  - Usa un solo temporizador.
- `App.jsx` lo activa al montar la página, y `/admin` y `/estadisticas` no cambian.

**Por qué**
- El cursor se perdía de vista al usar el mouse sobre la pantalla del visitante.
- En el quiosco nadie mueve el mouse, así que el cursor sigue oculto.
- Los `mousemove` falsos de Chromium, que llegan cuando la página cambia bajo un mouse quieto, lo dejarían visible para siempre si no se compara la posición.

**Lo que se probó, el 2026-12-19**
- **Vitest:** 8 pruebas en `cursor.test.js`, con un elemento simulado y temporizadores falsos. Pasan las 262 de la interfaz.
- **Navegador con el servidor real:**
  - El cursor partió oculto y apareció al moverlo.
  - A los 2,5 s seguía visible y a los 3,2 s quedó oculto, aunque llegó un evento sin cambio de posición.
  - Volvió con un movimiento de 1 píxel.
  - Con el mouse real del navegador apareció al moverlo y se ocultó solo a los 3,3 s.
- **`/admin`:** mantuvo el cursor normal (`auto`) sin la clase.

## Resumen del desfile retirado (2026-12-20)
- Se retira el resumen que aparecía al terminar cada vuelta del desfile, la pantalla «¡Aquí estamos todas!» de 30 s con la grilla de aves. Fue una decisión del equipo, porque ese resumen nunca se aprobó.
- Ahora, con 2 o más aves, sale una ficha por ave con su entrada de siempre, unos 6,8 s cada una, y al irse la última entra directo la primera. La vuelta se repite mientras sigan varias a la vista. Con una sola ave la ficha queda fija como antes.
- Se quitaron `ParadeSummary.jsx`, sus estilos, sus textos en `ficha.js`, la constante `PARADE_SUMMARY_MS` y las pruebas que solo cubrían el resumen.

## Pendientes
- Error conocido, sin efecto en la demostración: en `_paste_label` (`backend/api/imagen.py`), si un recuadro empieza fuera del cuadro por arriba, la etiqueta queda a media altura en vez de arriba, porque el índice negativo se cuenta desde abajo. Solo afecta a los cuadrados de depuración, que se encienden con `DEXSERVATORIO_DEPURAR_CUADROS=1` y están apagados por defecto. La prueba `test_boxes_outside_the_frame_do_not_fail` no fija esa posición. Se decidió no arreglarlo por ahora.
- Fase 5, calibración de la dominancia (TRACK_SPECIES_DOMINANCE) con video de la cámara real. Hoy la dominancia se reevalúa en cada cuadro con la ventana de los últimos 2 s mientras la pista siga viva, y por eso confirma pistas que empezaron ambiguas. En cisne.mp4 hubo tres pistas así, con ventanas de 75%, 71% y 71%. Opciones a decidir: (a) decidir una sola vez en los primeros 2 s, y si no hay una especie dominante la pista no se confirma nunca, o (b) medir la proporción sobre toda la vida de la pista y no solo sobre la última ventana. También hay que decidir el valor.
- Identificar la dirección y el tipo de stream de la cámara real del recinto (marca y modelo, y si entrega MJPEG, RTSP u otro).
- Elegir y agregar el archivo LICENSE (AGPL-3.0 o una licencia compatible) antes de publicar el repositorio en GitHub.
- Documentar el origen y la licencia de las imágenes del dataset antes de usarlo o publicarlo.
- Modo desfile: calibrar con video real el tiempo por ave (con 10 s y 6 aves una vuelta dura unos 65 s) y revisar qué pasa cuando una pista se pierde unos segundos y vuelve, porque el ave sale del ciclo y vuelve a entrar al final.
