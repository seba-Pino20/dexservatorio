# Interfaz web (Frontend)

Interfaz React generada con Vite en la carpeta `frontend/`. Está pensada para una pantalla grande no táctil: muestra el video a pantalla completa, oculta el cursor tras 3 s sin mover el mouse y despliega una ficha educativa a la derecha. Con una sola ave la ficha queda fija, y con 2 o más aves salen de a una en el modo desfile, unos 6,8 s cada ficha, y la vuelta se repite mientras sigan varias a la vista (ver «Modo desfile»).

## Requisitos
- Solo para modificar la interfaz: Node.js 22.19 (probado con npm 10.9.3). Para ejecutar el programa no hace falta, porque la interfaz viene compilada en `frontend/dist`.

## Instalación y pruebas
Desde la carpeta `frontend/`:

```powershell
cd frontend
npm install
```

Las pruebas de la interfaz (Vitest) no están en este repositorio: `carousel.test.js` y las demás pruebas de la interfaz se movieron a la carpeta de respaldo de desarrollo `Dexservatorio_respaldo_dev`, con la misma ruta (`frontend/src`). Para volver a correrlas se devuelven con el comando del `LEEME_RESTAURAR.txt` del respaldo y se ejecuta `npm test`. Verifican la rotación cada `N` segundos, la estabilidad con una sola ave, el cambio inmediato cuando el ave activa sale de la lista, el recorrido de las 6 especies del modo demostración y, para el recuadro, el margen, las esquinas, el suavizado, el punto de salida del trazo, la escala de `object-fit: contain`, el retraso de 0,4 s, los fundidos y el estado de cada pista. También está ahí `desfile.test.js`, con las pruebas del modo desfile. La última corrida, con las pruebas copiadas al repositorio solo para correrlas y borradas después, dio 226 pruebas aprobadas en 9 archivos. Sin esos archivos, `npm test` responde que no encuentra pruebas.

## Ejecución en un solo servidor (producción)
1. Compilar la interfaz (sin `VITE_MODO_DEMO`):
   ```powershell
   cd frontend
   Remove-Item Env:VITE_MODO_DEMO -ErrorAction SilentlyContinue
   npm run build
   cd ..
   ```
   Esto genera `frontend/dist` (ignorado por Git y sin la carpeta `demo/`).
2. Definir el origen del video y arrancar FastAPI desde la raíz del repositorio:
   ```powershell
   $env:DEXSERVATORIO_VIDEO_SOURCE = "<ruta o URL del video>"
   .venv\Scripts\python.exe -m scripts.iniciar_servidor
   ```
   FastAPI sirve la interfaz compilada en `http://127.0.0.1:8000/`, el flujo MJPEG en `/video`, las pistas de seguimiento por SSE en `/api/seguimiento` y las fichas en `/api/aves`.

   Variables opcionales al arrancar el servidor:
   - `DEXSERVATORIO_BD`: ruta de otra base de avistamientos, por ejemplo una copia para probar sin ensuciar la real.
   - `DEXSERVATORIO_DEPURAR_CUADROS=1`: dibuja en el video el cuadrado y el nombre de cada detección del modelo. Apagado por defecto, porque el seguimiento se ve con el recuadro de esquinas redondeadas.

   **Caché del navegador.** `index.html` se envía con `Cache-Control: no-cache`, así el navegador pregunta en cada carga si cambió y una actualización se ve sin Ctrl+F5, también en el perfil propio del modo quiosco. Los archivos de `assets/` llevan un hash en el nombre y se envían con `max-age=31536000, immutable`. La API y el video van con `no-store`. Al recompilar la interfaz no hace falta reiniciar el servidor, que lee `frontend/dist` en cada petición.

## Compilación legible
`npm run build` deja el código propio sin minificar y el de React en un archivo aparte, para poder abrir `frontend/dist/assets` y leer lo que corre en el navegador (`vite.config.js`, opciones `minify: false` y `advancedChunks`).
- `dist/assets/index-<hash>.js`: el código propio de la interfaz, unas 1500 líneas con los nombres de las funciones tal como están en `src`. El compilador no conserva los comentarios.
- `dist/assets/react-<hash>.js`: React, React DOM y su planificador, sin minificar.
- `dist/assets/index-<hash>.css`: los estilos, sin minificar.
- `dist/estadisticas.html` con `dist/assets/estadisticas-<hash>.js` y `.css`: la página de estadísticas, también sin minificar. Usa el mismo `react-<hash>.js`.
- Tamaño de `dist`: 625 KB (gzip unos 124 KB) contra 252 KB (gzip unos 80 KB) con todo minificado. Como la interfaz se sirve desde el mismo PC, la diferencia no se nota al cargar.
- Para volver a minificar se quitan esas opciones de `vite.config.js` y se compila de nuevo.

## Servidor de desarrollo (`npm run dev`)
`npm run dev` queda **solo para desarrollo** de la interfaz:

- **Con backend en paralelo**: iniciar `scripts.iniciar_servidor` en una terminal y `npm run dev` dentro de `frontend/` en otra. El proxy de `vite.config.js` reenvía `/api` (incluido el canal `/api/seguimiento`) y `/video` a `http://127.0.0.1:8000`.
- **En modo demostración (sin backend)**: usa las 6 especies de la semilla con `miniatura: null` y reproduce en bucle y sin sonido `frontend/public/demo/demo.mp4` (o muestra fondo oscuro si no existe). La carpeta `frontend/public/demo/` está ignorada por Git y hoy está en la carpeta de respaldo de desarrollo (era una copia de un video de prueba anterior), así que sin ella el modo demostración muestra el fondo oscuro con el recuadro de mentira.
  ```powershell
  cd frontend
  $env:VITE_MODO_DEMO = "true"
  npm run dev
  ```

## Cómo ajustar el recuadro de seguimiento
Los valores están juntos, con comentarios, al principio de `frontend/src/recuadro.js`. Se cambian ahí y se recompila con `npm run build` dentro de `frontend/`. El navegador solo necesita recargar la página, sin reiniciar el servidor.

| Constante | Valor actual | Qué hace |
|---|---|---|
| `BOX_MARGIN_RATIO` | 0,06 | Margen entre el ave y el recuadro, como fracción del lado mayor del recuadro del ave. |
| `BOX_MARGIN_MIN_PX` | 8 | El margen nunca baja de este valor, en píxeles de pantalla. Sirve para aves chicas o lejanas. |
| `BOX_RADIUS_RATIO` | 0,2 | Radio de las esquinas, como fracción del lado menor del recuadro. |
| `BOX_RADIUS_MIN_PX` y `BOX_RADIUS_MAX_PX` | 10 y 30 | Límites del radio. Nunca pasa de la mitad del lado menor. |
| `BOX_STROKE_PX` | 3 | Grosor del trazo de color. |
| `BOX_COLOR` | `#00b6dd` | Color del recuadro confirmado, de su destello y del trazo hasta la ficha. Es el mismo `--accent` de `index.css` y una prueba revisa que coincidan. Es el único lugar donde se define. |
| `BOX_UNDER_STROKE_PX` y `BOX_UNDER_OPACITY` | 7 y 0,4 | Grosor y opacidad del contorno oscuro que va debajo, para que se lea sobre cualquier fondo. |
| `BOX_EDGE_PX` y `BOX_EDGE_OPACITY` | 1 y 0,85 | Borde oscuro muy fino a cada lado del trazo, para que el cian se lea sobre cielos claros. |
| `BOX_GLOW_PX` y `BOX_GLOW_COLOR` | 4 y blanco translúcido | Brillo suave en el borde. |
| `SMOOTHING_MS` | 90 | Constante de tiempo del suavizado al seguir al ave. Más alto, sigue más lento. |
| `MAX_FRAME_DT_MS` | 100 | Tiempo máximo entre cuadros que se usa en el suavizado, para que un cuadro lento no dé un salto brusco. |
| `SCREEN_EDGE_INSET_PX` | 4 | Distancia mínima al borde de la pantalla: un ave pegada al borde deja el recuadro dentro y con el trazo completo. |

Las medidas están en píxeles de la pantalla. En una pantalla más grande que 1280x720 se pueden subir los límites en la misma proporción.

## Secuencia al confirmarse un ave
Cuando una pista se confirma y con eso aparece la ficha, se muestra una secuencia corta:
1. **Destello** de unos 300 ms: un rectángulo redondeado que se expande un 22% desde su centro y se desvanece, y un leve brillo en el borde del recuadro.
2. **Trazo viajero** de unos 450 ms: un segmento luminoso (8% del largo de la curva, con estela que se desvanece) sale del borde del recuadro y recorre una curva de Bézier suave, con aceleración suave, hasta el borde de la ficha. No se dibuja la línea completa, solo el segmento viajando. El punto de salida es donde la recta entre el centro del recuadro y el punto de anclaje de la ficha cruza el borde del recuadro. Si el punto de anclaje queda dentro del recuadro, el trazo no se pasa de ahí. La curva se calcula con el recuadro suavizado que se veía al confirmarse y el punto de anclaje de la ficha: su borde izquierdo en pantallas anchas y su borde superior en el teléfono vertical.
3. **Llegada**: un pequeño destello en el punto de llegada y recién ahí empieza la animación de entrada de la ficha. La ficha ya está lista pero espera sin verse hasta que el trazo llega.

- Solo ocurre con el ave cuya ficha aparece por esa confirmación (no había ficha a la vista). No se repite si la ficha rota por el carrusel, si la misma ave sigue confirmada o si se confirma otra ave mientras ya hay una ficha.
- Con `prefers-reduced-motion` no hay secuencia: la ficha aparece directo.
- La ficha no se retrasa más de 500 ms por la secuencia. Medido en el navegador a velocidad normal: la ficha queda lista a los 8 ms de confirmarse y su entrada empieza a los 477 ms (469 ms después).
- Tiempos y forma, todos en constantes al principio de `frontend/src/secuencia.js`: `FLASH_MS`, `TRAVEL_START_MS`, `TRAVEL_MS`, `ARRIVAL_FLASH_MS`, `COMET_LENGTH_FRACTION`, `CURVE_BEND` (curvatura), `CURVE_REACH`, `FLASH_EXPAND` (0,22), `FLASH_GLOW_PX` y `ANCHOR_MARGIN_PX`. Si se suben `TRAVEL_START_MS` o `TRAVEL_MS`, hay que mantener su suma en 500 ms o menos (`MAX_FICHA_DELAY_MS`). Después de cambiarlas se recompila con `npm run build`.
- **Cámara lenta para revisarla**: se agrega `?lento=4` a la dirección, por ejemplo `http://127.0.0.1:8000/?lento=4`, y el cierre del recuadro, el destello, el trazo, la llegada y la entrada de la ficha duran 4 veces más. Sirve cualquier factor de 1 a 20. El seguimiento de las aves en sí (la edad de la pista) no cambia, porque viene del servidor.

## Ficha para niños pequeños
La ficha está pensada para niños de unos 5 años, que muchas veces la escuchan de un adulto. Habla el ave, en primera persona.
- De arriba hacia abajo:
  - el nombre común en un cartel lila
  - la foto dentro de un marco con el mismo cian del recuadro del video, con el globo «¡Búscame en el recuadro!»
  - tres tarjetas redondas con su ícono y su pregunta: «¿Qué como?», «¿Dónde vivo?» y «¿Cómo estoy?»
  - el dato curioso con una estrella, bajo «¿Sabías que...?»
  - el nombre científico muy chico al final
- La familia no se muestra, pero sigue en la base y se edita en /admin. El panel de administración edita los mismos 7 campos con sus nombres de siempre. Las preguntas y el globo son textos fijos de la interfaz (`FICHA_LABELS` y `PHOTO_CAPTION` en `escritura.js`) y no se guardan.
- El panel es claro, de celeste a crema, con borde cian. Detrás pasa un paisaje de nubes, cerros y árboles en tres capas (`src/paisaje/*.svg`), y el mismo paisaje pasa dentro del marco de la foto. Solo se mueve con `transform`, sin destellos ni cambios de brillo, y con `prefers-reduced-motion` queda quieto.
- Letra redondeada (Comic Sans MS, que trae Windows). Si no está, se usa la letra del sistema.
- Íconos SVG propios en `src/FichaDibujos.jsx`: un plato con un pescado y una hoja, un nido con dos huevos, un escudo con un corazón y una estrella sonriente.
- Tamaños: el nombre mide 4,6vh, con mínimo de 1,7rem, unos 50 px en 1080p y 35 px en 768p. Los datos y el dato curioso miden 2,6vh, unos 28 px y 20 px. Las preguntas miden 2vh.
- El color no es la única señal: cada tarjeta tiene su pregunta escrita y su ícono. El texto oscuro sobre las tarjetas tiene un contraste de 9,6:1 o más.
- La foto usa el alto que sobra. Si el marco queda bajo (170 px o menos), la foto ocupa el marco entero y el paisaje de adentro se oculta.
- Una prueba abre la app en Edge sin ventana y revisa las 6 fichas en 1920x1080 y 1366x768: que no haya desborde ni texto cortado, que nada salga del panel y que el recuadro del video quede solo sobre la especie de la ficha.

## Animación de la ficha
Cuando aparece un ave, la ficha se descubre de arriba hacia abajo con un barrido de 400 ms (primero el marco) y después los textos se escriben como en una máquina de escribir, con un cursor de bloque que parpadea al final de la línea que se está escribiendo. La foto del recorte aparece con un fundido al inicio.

- **Orden de escritura**: nombre común, nombre científico, familia, estado de conservación, alimentación, hábitat (cada campo con su etiqueta y luego su valor) y al final la descripción.
- **Velocidad pedida**: 25 ms por letra en nombres y campos y 10 ms por letra en la descripción. Con los textos reales de las 6 especies (unas 390 letras) eso son unos 7 s. Por eso hay un tope: `TYPING_MAX_MS` (3000 ms) y, si el texto no cabe, todas las velocidades bajan en la misma proporción (la descripción sigue siendo 2,5 veces más rápida). Con los datos actuales quedan en unos 9 ms por letra en nombres y campos (entre 8,7 y 9,6 según la especie) y 3,6 ms en la descripción. La pausa entre textos cuenta dentro del tope. La última letra se escribe a los 3,4 s (400 ms de barrido más 3000 ms de escritura) y el cursor sigue parpadeando 700 ms más.
- **Para acercarse a los 25 ms** hay que subir `TYPING_MAX_MS`. Con unos 7500 ms se escribe a la velocidad pedida. El tiempo total es el barrido más `TYPING_MAX_MS`.
- Todos los ajustes están juntos al principio de `frontend/src/escritura.js`: `SWEEP_MS` (400), `MS_PER_CHAR` (25), `MS_PER_CHAR_DESCRIPTION` (10), `ELEMENT_GAP_MS` (40, pausa entre textos), `CURSOR_BLINK_MS` (530), `FINAL_CURSOR_HOLD_MS` (700) y `TYPING_MAX_MS` (3000). El fundido de la foto está en `frontend/src/ficha.js` (`PHOTO_FADE_MS`). Después de cambiarlos se recompila con `npm run build`.
- **Sin saltos**: cada letra es un elemento que React dibuja una sola vez, invisible, y es el CSS el que las va mostrando con su retraso. El texto completo ocupa su lugar desde el inicio, así que la ficha no cambia de alto mientras se escribe (medido: 652 px en todos los instantes). No hay un render de React por letra.
- **Una sola vez por ave**: se escribe cuando aparece un ave nueva o cuando la ficha cambia a otra. Si se actualiza la misma ave (llegan datos nuevos cada segundo) no se vuelve a escribir. Si cambia de ave a mitad de la escritura, la ficha se crea de nuevo y empieza la nueva.
- **Garantía de texto completo**: pase lo que pase, el texto nunca queda a medias. Si la ficha sigue visible 150 ms después del tiempo previsto de escritura se le pone la clase `is-typed` (todas las letras visibles) y al terminar el cursor final la clase `is-calm` (sin cursor). Si el navegador cancela las animaciones, o la ficha se está yendo, el texto completo se muestra de inmediato. Los datos nuevos de la misma ave no reinician ese reloj, solo cambiar de ave lo hace.
- **El carrusel espera**: si toca rotar la ficha mientras se escribe, la rotación se retrasa (se vuelve a mirar cada 100 ms) hasta que termine.
- **Lectores de pantalla**: cada texto lleva una copia completa oculta a la vista (`sr-only`) y las letras sueltas están marcadas con `aria-hidden`, así se lee el texto entero y no letras a medias.
- **Movimiento reducido**: con `prefers-reduced-motion` no hay barrido, ni escritura, ni cursor. La ficha aparece completa.
- **Cámara lenta**: `?lento=4` alarga también el barrido, la escritura, el cursor, y el fundido de la foto.
- Es solo CSS y JavaScript, sin dependencias nuevas.

## Modo desfile (varias aves a la vista)
Con 2 o más aves a la vista al mismo tiempo, la ficha pasa a un modo desfile: las aves salen una por una, cada una con su ficha. Al irse la última ficha entra directo la de la primera ave y la vuelta se repite, mientras sigan varias a la vista. No hay pantalla de resumen. Con una sola ave todo queda como antes, sin desfile ni indicador, y sin aves se ve «Observa el humedal».

- **Cada turno**: el recuadro de esa especie se ve en el video (es el filtro de siempre, solo se dibuja la especie de la ficha) con el destello de confirmación, el trazo viajero sale de su recuadro hasta la ficha, y la ficha entra con el barrido, la foto y la escritura de siempre. Al cumplirse el tiempo, la ficha se va con un fundido y un leve descenso de 300 ms (`ficha-out`) y recién al terminar entra la siguiente.
- **Recuadro de donde sale el trazo**: la pista confirmada más grande de la especie y, a igual tamaño, la más antigua (`pickParadeFrame`). Si no hay recuadro de esa especie, o hay otra secuencia en curso, la ficha entra sin trazo.
- **Orden**: el de llegada, que es el momento en que el ave aparece por primera vez en `/api/aves`. Si llegan varias en la misma respuesta, se ordenan como vienen en la lista. El orden no cambia cuando la API refresca.
- **Aves que entran y salen**: una ave nueva se agrega al final y no interrumpe a la actual. Si sale otra ave, se quita del ciclo sin cortar la ficha. Si sale justo la que se muestra, su ficha se va con la transición normal y entra la que le seguía.
- **Tiempo por ave**: 6 s desde que llega el trazo (`PARADE_DWELL_MS`), más los 0,47 s del trazo y los 0,3 s de la salida, unos 6,8 s por turno. No usa `rotation_seconds`, que sigue siendo el del carrusel de una sola ave. Nunca baja de la llegada del trazo más el barrido, la escritura completa y el cursor final (`PARADE_FLOOR_MS`, 4570 ms), y como en el carrusel no se cambia mientras la ficha se está escribiendo.
- **Fin de la vuelta**: después de la última ave entra la primera con la misma transición de siempre y el indicador vuelve a «1 de N». Si una ave llegó a mitad de la vuelta, sale antes de volver a la primera.
- **Indicador**: debajo de la ficha, en la fila del nombre científico (que pasa a la izquierda), un punto por ave con el actual más grande y en cian, y el texto «2 de 5». El texto no depende del color y un lector de pantalla lo anuncia. Sin desfile el indicador sigue en la página pero oculto, porque agregar o quitar un elemento del panel hace que el navegador reinicie el paisaje de la foto (el marco es un contenedor con unidades `cqh`).
- **Movimiento reducido**: sin trazo ni desplazamiento, la ficha que sale y la que entra solo hacen un fundido.
- **Cámara lenta**: `?lento=4` alarga también el tiempo por ave y la salida de la ficha.
- **Sin servidor**: en modo demostración, `?desfile=5` en la dirección simula 5 aves a la vista con su pista confirmada (sirve de 2 a 6). Sin el parámetro el modo demostración es el de siempre.
- Lógica pura en `src/desfile.js` (`createParadeState`, `updateParadeBirds`, `nextParadeBird`, `isParadeActive`, `paradeProgress`), sin React y sin reloj propio: el tiempo entra por parámetro. Los ajustes van al principio del archivo: `PARADE_MIN_BIRDS` (2), `PARADE_DWELL_MS` (6000), `FICHA_OUT_MS` (300) y `PARADE_TICK_MS` (50, cada cuánto se revisa si toca cambiar). `App.jsx` usa `carousel.js` con 0 o 1 ave y `desfile.js` con 2 o más.
- Medido con el programa real, `demo_aves_v2.mp4` y 10 s por ficha, en la escena final con las 6 especies: el desfile se encendió con la segunda ave, pasaron las 6 en orden de llegada y volvió al cisne. Cada cambio tardó unos 0,35 s de salida y 0,47 s de trazo hasta que la ficha empezó a entrar, y cada ficha terminó de escribirse antes de irse.

## Dos paneles
A pedido del profesor tras la predefensa, la pantalla se divide en dos columnas: el video a la izquierda y la ficha fija a la derecha. La ficha ya no tapa el video ni cambia de lado.

- El panel de la ficha mide cerca del 27% del ancho (`--panel-width: clamp(20rem, 27vw, 34rem)`), unos 518 px en 1920x1080 y unos 369 px en 1366x768, y siempre está visible, así el video no cambia de tamaño cuando aparece o se va un ave.
- El video se muestra completo con `object-fit: contain`, con franjas oscuras arriba y abajo. Con `cover`, en una columna más angosta que 16:9 se recortaban los costados, justo donde pueden estar las aves. Los recuadros se calculan sobre el área del video y no sobre toda la ventana.
- El nombre común es el texto más grande (5vh: 54 px en 1080p y 38,4 px en 768p). Los tamaños crecen con la altura de la pantalla (`clamp` con `vh`).
- Sin aves, el panel muestra "Observa el humedal" y "Cuando aparezca un ave, aquí verás quién es." (`EMPTY_TITLE` y `EMPTY_TEXT` en `ficha.js`). El mensaje aparece cuando la ficha terminó de irse (300 ms de espera) y se oculta al instante cuando llega un ave, así los dos textos nunca se ven encima. Si el ave llega por una confirmación, el mensaje sigue a la vista mientras la ficha espera el trazo (unos 0,5 s) y se oculta cuando la ficha entra (`showsEmptyMessage` en `ficha.js`). En el cambio de ave del desfile no aparece, porque hay aves a la vista.
- Margen y tarjetas: hay un margen alrededor de toda la pantalla (`--screen-margin`) y un espacio entre los paneles (`--panel-gap`), los dos con `clamp` y `vh`. El video y la ficha son tarjetas con borde de 2 px y esquinas apenas redondeadas. El video tiene su propio fondo negro, así las franjas de arriba y abajo se ven como parte del video. En el centro del espacio va una línea celeste (`--accent`, el mismo de los bordes y las etiquetas de la ficha) de al menos 3 px y 4 px en 1080p. El recuadro del ave confirmada usa el mismo cian, así la pantalla tiene una sola paleta.
- Como el área del video ya no empieza en la esquina de la ventana, el recuadro que dispara el trazo hacia la ficha se lleva a coordenadas de la ventana con `toWindowRect` antes de dibujar el destello y el trazo.
- La miniatura solo usa el alto que sobra, así el nombre, los datos y la descripción se leen completos.
- En teléfono vertical (modo red) el video va arriba y la ficha abajo. En teléfono horizontal se quita la miniatura y los datos van en dos columnas.

Medido el 2026-12-11 en el navegador con `demo_aves_v2.mp4`:

| Pantalla | Margen | Espacio y línea | Área del video | Ficha | Nombre común | Datos | Descripción |
|---|---|---|---|---|---|---|---|
| 1920x1080 | 17 px | 32 px, línea de 4 px | 1335 px de ancho | 518 px de ancho | 54 px | 27 px | 24,8 px |
| 1366x768 | 12 px | 23 px, línea de 3 px | 950 px de ancho | 369 px de ancho | 38,4 px | 19,2 px | 17,7 px |

Medido el 2026-12-12 con la ficha al 27%: en los dos tamaños las fichas de las 6 especies se leen completas y los recuadros calzan sobre las aves, también en la escena final con las 6 a la vez. Con el nombre a 6vh, "Martín Pescador Grande" ocupaba 3 líneas en 1366x768 y su descripción quedaba cortada, por eso el nombre bajó a 5vh. Una descripción de 300 caracteres no entra en ninguno de los dos tamaños, ni con la miniatura en su mínimo. Lo que sí entra en 1366x768, según los demás textos de cada especie: 211 caracteres con el queltehue (el caso más justo), 246 con el cisne y el martín pescador, 281 con la tagua y 315 con el chucao y la loica. Las descripciones actuales llegan a 197 caracteres y entran todas. Por eso el máximo de la descripción en el panel de administración es 200 caracteres. Las capturas quedaron fuera del repositorio.

## Tamaños de pantalla de la ficha
La ficha se adapta a la altura y al formato de la pantalla con reglas de `src/index.css`:
- Desde 900 px de alto (por ejemplo 1920x1080) se ve con el tamaño completo.
- Con menos de 900 px de alto (1280x720 y 1366x768) se achican la miniatura (entre 5,5 y 8 rem según el alto), los espacios y las letras, sin bajar de 1 rem en los textos.
- Con 520 px de alto o menos (teléfono horizontal, 844x390) se oculta la miniatura, los datos van en dos columnas y la ficha se angosta a 24 rem como máximo.
- En un teléfono vertical (hasta 700 px de ancho, 390x844) la ficha va abajo, a todo lo ancho y con un máximo del 70% del alto, con los datos en dos columnas.
- Si aun así no cupiera, solo la descripción se achica y tiene su propio desplazamiento, con un mínimo de 4,5 rem, en vez de quedar cortada. En el teléfono se puede deslizar. En la pantalla del recinto, que no es táctil, no se desplaza.
- Medido con la descripción más larga (190 caracteres) y el nombre más largo (Martín Pescador Grande) en los 5 tamaños: en todos la descripción se vio completa y sin desplazamiento, con la ficha dentro de la pantalla.

## Recuadro de seguimiento
Sobre el video se dibuja un rectángulo de esquinas redondeadas por cada ave que el servidor está siguiendo, con el recuadro que ya llega por `/api/seguimiento` y un margen del 6% (mínimo 8 px). Tiene un trazo fino de 3 px con un borde oscuro de 1 px pegado a cada lado (opacidad 0,85), un contorno oscuro más ancho debajo (7 px, opacidad 0,4) y un brillo suave en el borde, con uniones redondeadas. Aparece cuando la pista lleva 0,4 s de vida, con un fundido de entrada de 150 ms, para no marcar detecciones sueltas que desaparecen enseguida. Mientras se analiza es blanco. A los 2 s pasa en 250 ms al turquesa de marca del parque (`#00b6dd`) y aparece la ficha. El destello y el trazo hasta la ficha usan el mismo color. Si el ave se va antes, se desvanece en 300 ms.

- **Solo el ave de la ficha**: con una ficha abierta, el recuadro se dibuja solo sobre las aves de esa especie (en todos sus individuos). Cuando el carrusel cambia la ficha, el recuadro pasa a la nueva especie en el mismo cuadro de animación, porque se filtra en el mismo render (`visibleFrames` en `recuadro.js`). Una pista que todavía se analiza no tiene especie y no se dibuja mientras haya ficha. Sin ficha abierta se dibujan todas las pistas, con el blanco del análisis y la confirmación que abre la primera ficha. El seguimiento, el suavizado y el registro siguen para todas las aves, solo cambia lo que se dibuja. Si el ave de la ficha sale del cuadro, su recuadro se desvanece y no se encuadra otra especie hasta que cambia la ficha.

- **Seguimiento suave**: la posición y el tamaño se interpolan de forma exponencial con una constante de 90 ms y un tiempo entre cuadros acotado a 100 ms. La primera vez aparece directo en su lugar y el estado de las pistas que ya no existen se limpia. Con `prefers-reduced-motion` no hay suavizado.
- **Ave pegada al borde**: el recuadro se mete dentro de la pantalla a 4 px del borde, así el trazo y el brillo no quedan cortados. Si el ave sale entera de la pantalla, no se dibuja nada.

- El video se muestra completo con `object-fit: contain` en su columna. La posición del ave se calcula con la misma escala y las mismas franjas, así que el recuadro sigue sobre el ave en cualquier tamaño de pantalla.
- En modo demostración (`VITE_MODO_DEMO=true`) no hay servidor: `demoData.js` entrega un seguimiento de mentira con un ciclo de 9 s (2 s analizando, 4 s confirmada, un momento perdiéndose y un rato sin ave).

## Cursor del mouse
- El cursor se ve mientras se mueve el mouse y se oculta solo tras 3 s sin moverlo (`CURSOR_IDLE_MS` en `cursor.js`). Vuelve a aparecer con el mínimo movimiento.
- `cursor.js` pone o quita la clase `cursor-hidden` en el elemento raíz, y `index.css` oculta el cursor con esa clase. Al abrir la página parte oculto, así el quiosco no muestra un cursor suelto.
- Solo cuenta un movimiento si cambió la posición en pantalla. Chromium manda `mousemove` falsos cuando la página cambia bajo un mouse quieto, y con la ficha animada el cursor no se ocultaría nunca.
- Usa un solo temporizador aunque lleguen muchos eventos. El tiempo no se multiplica con `?lento`, porque no es una animación.
- `/admin` y `/estadisticas` no cargan `index.css` ni `cursor.js` y muestran el cursor normal.

## Contador de FPS
- Arriba a la derecha del video hay un texto chico, por ejemplo `FPS 27,4`, con fondo oscuro semitransparente y letra de 2,6vh (unos 28 px en 1080p).
- Son los cuadros por segundo que termina el detector en el servidor, promedio del último segundo, no los que dibuja el navegador. Llega en `fps_informativo` de `/api/aves`, que la página ya consulta cada 1 segundo. Sin dato, o sin conexión, muestra `FPS --`.
- Es visible por defecto. La tecla F lo oculta o lo muestra mientras la página está abierta, y `?fps=0` en la dirección lo deja oculto desde el inicio. No tiene botones.
- Va por debajo de la capa de los recuadros (`z-index` 4 contra 5) y no recibe clics, así no tapa ni mueve los recuadros, la ficha ni el video. En 1920x1080 y 1366x768 queda en la franja negra de arriba del video.
- Con un archivo de video, el servidor lo reproduce a su velocidad original (30 cuadros por segundo en la demo), así que el contador no pasa de unos 30 aunque la GPU alcance más.

## Estructura principal
- `src/carousel.js`: estado del carrusel, elección de la siguiente ave y temporizador de rotación. Se usa con 0 o 1 ave.
- `src/desfile.js` y `src/ParadeIndicator.jsx`: modo desfile con 2 o más aves y su indicador «2 de 5».
- `src/BirdModal.jsx`: la ficha para niños pequeños, con el nombre en un cartel, la foto con su globo, tres datos, el dato curioso y el nombre científico. La ficha no muestra la confianza ni la hora.
- `src/FichaDibujos.jsx`: los íconos SVG de la ficha y el paisaje en movimiento. Los dibujos del paisaje están en `src/paisaje/`.
- `src/demoData.js`: datos simulados de las 6 especies para `VITE_MODO_DEMO=true`, y con `?desfile=N` un desfile de prueba con N aves a la vista.
- `src/recuadro.js`: lógica pura del recuadro (margen, esquinas, suavizado, borde del rectángulo para el trazo, escala de `object-fit: contain`, desvanecimiento y estado de cada pista), sin React.
- `src/TrackingBox.jsx`: capa SVG sobre el video con un rectángulo redondeado por ave. Se alimenta del canal `/api/seguimiento` (SSE) y, en modo demostración, de un seguimiento de mentira de `demoData.js`.
- `src/App.jsx`: pantalla completa, consulta a `/api/aves` cada 1 segundo (y de inmediato cuando el recuadro confirma un ave) y aviso `"Sin conexión con el servidor"` si pasa un tiempo sin respuesta.
- `src/conexion.js`: lógica pura de la conexión y de la vigilancia del panel, con los tiempos agrupados al inicio:
  - `FETCH_TIMEOUT_MS` (2500): máximo que espera cada pedido a `/api/aves`. Nunca hay dos pedidos a la vez, así un pedido colgado no ocupa más conexiones del navegador.
  - `OFFLINE_AFTER_MS` (5000): sin una respuesta buena en ese tiempo aparece «Sin conexión» y el panel queda sin aves, con «Observa el humedal». Cuenta igual si los pedidos fallan o si quedan colgados.
  - Al volver la conexión se abren de nuevo el video y el canal de seguimiento (`/api/seguimiento`), que pudieron quedar colgados. El recuadro vuelve a dibujarse desde cero.
  - `EMPTY_PANEL_LIMIT_MS` (10000, con el factor de cámara lenta): si el panel pasa ese tiempo sin ficha y sin mensaje, se vacía la lista y el panel se vuelve a montar con «Observa el humedal». Se revisa cada `PANEL_CHECK_MS` (1000).
- `src/fps.js` y `src/FpsCounter.jsx`: formato del contador de FPS, la tecla F y `?fps=0`.
- `src/index.css`: estilos de alto contraste (mayor a 4,5:1), tipografía del sistema y transición suave del panel.

## Página de estadísticas
Es una segunda página de la misma compilación, aparte de la del visitante, que no la enlaza ni la carga. `vite.config.js` tiene dos entradas (`index.html` y `estadisticas.html`) y las dos comparten el archivo de React.
- `estadisticas.html` y `src/estadisticas/main.jsx`: punto de entrada.
- `src/estadisticas/Estadisticas.jsx`: tarjetas, gráficos, tabla de los últimos avistamientos, botón "Descargar CSV" y aviso "Aún no hay avistamientos registrados" cuando la base está vacía. Consulta `/api/estadisticas` al abrir y con el botón "Actualizar", no cada cierto tiempo.
- `src/estadisticas/graficos.js`: cálculo de ejes y barras sin React, con sus pruebas en Vitest. Los gráficos son SVG propios, sin librerías. Un día o una hora sin avistamientos se dibuja como una marca baja en cero y no se omite.
- `src/estadisticas/estadisticas.css`: mismos colores y letra que la ficha, con cursor visible y desplazamiento, porque la usa el personal con mouse.
- En `npm run dev` se abre en `http://localhost:5173/estadisticas.html`, con el backend andando para que responda `/api/estadisticas`.

## Panel de administración
Tercera página de la misma compilación, sin enlace desde la del visitante. Ver "Panel de administración de fichas" en `docs/instalacion.md`.
- `admin.html` y `src/admin/main.jsx`: punto de entrada.
- `src/admin/Admin.jsx`: lista de las 6 especies y formulario con los 7 textos, con un contador de caracteres por campo, "Guardar" y "Descartar cambios". Pide confirmación antes de cambiar de especie con cambios sin guardar.
- `src/admin/formulario.js`: validación y mensajes sin React, con las mismas reglas del servidor, y sus pruebas en Vitest. Los largos máximos los entrega el servidor.
- `src/admin/admin.css`: mismos colores que la ficha. En una ventana angosta la lista de especies va arriba del formulario.
