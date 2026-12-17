# Plan de confirmación por seguimiento y anillos en el video

Notas del equipo de desarrollo. Resumen del plan aprobado, para no depender de la memoria de la conversación.

## Objetivo
- Una detección solo se muestra y se registra como avistamiento si la misma ave lleva unos 2 s analizada.
- En el video, en lugar del cuadrado, dos círculos concéntricos hechos de arcos con espacios, estilo Pokédex. Uno gira en sentido horario y el otro en antihorario. Cada uno gira 1 s hacia su lado y el segundo siguiente invierte el giro, como si enfocara. Siguen al ave.
- A los 2 s los arcos se cierran, cambian de color y aparece la ficha.
- Si el ave se va antes, los anillos se desvanecen en 300 ms y no queda registro.

## Decisiones tomadas
1. Seguidor propio en Python puro, sin dependencias nuevas.
2. Los anillos se envían al navegador por un canal SSE en `GET /api/seguimiento`.
3. Umbral de 0,70 por cuadro, con tolerancia de huecos de unos 0,3 s (a calibrar). El detector no se toca.
4. Se guarda y se muestra el promedio de la pista, calculado solo con los cuadros de la especie ganadora.
5. Final de la animación: cierre de arcos y cambio de color.
6. El nombre aparece solo en la ficha, no sobre el video.
7. El cuadrado queda como bandera de depuración, apagada por defecto.
8. La base de avistamientos se ubica con la variable propia `DEXSERVATORIO_BD` (ruta del archivo), independiente de `DEXSERVATORIO_DATOS`. Las corridas de prueba con video real se hacen sobre una copia.

## Seguimiento por posición, no por especie
- La pista sigue al ave por su posición. Si el modelo alterna el nombre de la misma ave (por ejemplo tagua y queltehue), la pista no se parte.
- La especie se decide por mayoría dentro de los 2 s y solo se confirma si la ganadora aparece en una proporción alta de los cuadros. El valor se propone con los datos de la medición del paso 0.
- Si el nombre alterna sin una especie dominante, no se confirma.

## Diseño
- Cada pista busca la detección con mayor IoU contra su recuadro predicho, con respaldo por distancia entre centros. Estados: analizando, confirmada y perdiendo.
- Los 2 s se miden con reloj y no en cuadros. Una pista confirmada que se pierde reutiliza la retención de 2 s de hoy.
- La regla de 5 minutos por especie no cambia. El registrador solo recibe pistas confirmadas.
- Los círculos se dibujan en el navegador con SVG sobre el video. `/api/aves` sigue cada 1 s con la ficha, solo de pistas confirmadas.

## Bloques
0. Medición con el video de prueba anterior (sin commit).
1. Seguimiento puro con pruebas.
2. Pipeline con confirmación y registro.
3. Canal SSE y retiro del cuadrado del video.
4. Frontend con anillos y pruebas de Vitest.
5. Integración visual, calibración y documentación.

Los bloques 0 a 2 van primero. Después del bloque 2 se revisan los resultados antes de seguir con el 3.
