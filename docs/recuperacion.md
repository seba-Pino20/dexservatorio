# Respaldo y recuperación

## Qué se respalda y cuándo
- Se respaldan `data\dexservatorio.db` (avistamientos y fichas) y `data\semilla_especies.json`. No se respaldan el origen de la cámara (`origen.bin`, cifrado con DPAPI), los logs, el modelo ni el video.
- Las copias se hacen en cuatro momentos, cada uno con su rotación:

| Cuándo | Rotación | Se conservan | Regla |
|---|---|---|---|
| Al iniciar, antes de registrar avistamientos | `inicio` | 7 | No se copia si ya hay una de inicio de menos de una hora |
| Después de cada guardado bueno en `/admin` | `admin` | 7 | Siempre |
| Cada 6 horas mientras el programa corre | `periodica` | 12 | No se copia si la base y la semilla no cambiaron desde la copia más nueva de cualquier rotación |
| Al cerrar con `detener_demo.bat` (cierre ordenado) | `periodica` | las mismas 12 | Igual que la de cada 6 horas, con un tope de 3 s para la copia y el envío juntos |

- Cada copia es una carpeta con la fecha y la hora en el nombre, por ejemplo `respaldos\inicio\20261218-224248`, con los dos archivos.
  - La base se copia con la API de respaldo en línea de SQLite, que es segura con el programa encendido.
  - Se verifica con `PRAGMA integrity_check` y revisando que haya especies. Si no pasa, se descarta y queda el error en el log.
- **Al iniciar:** no se hace una copia nueva si ya hay una de inicio verificada de hace menos de una hora.
- **Rotaciones:** cada una se poda sola. Los reinicios seguidos nunca borran las copias de `/admin` ni las periódicas. Una copia mala nunca reemplaza a una buena.
- **Si el respaldo falla:** nunca detiene ni demora el arranque, el guardado ni el cierre. El arranque espera la copia local como máximo 2 s y el cierre como máximo 3 s.
- **Cierre ordenado:** `detener_demo.bat` primero pide el cierre con `POST /api/cerrar`, una ruta que solo acepta pedidos desde 127.0.0.1 y que la interfaz no usa. El servidor corta el video y el seguimiento abiertos después de 1 s, hace la copia al cerrar y sale con el código 10, que el supervisor toma como «detener» sin reiniciarlo. Si el servidor no responde en 2 s, o sigue corriendo a los 6 s, el `.bat` lo cierra a la fuerza como antes.
- **Límite del cierre:** el apagado de Windows, cerrar la sesión y `Stop-ScheduledTask` no pasan por el cierre ordenado: terminan el programa a la fuerza. En esos casos no hay copia al cerrar y solo protegen las copias al guardar en `/admin`, la de cada 6 horas y la del inicio siguiente.

## Dónde quedan las copias
- **En el equipo:** siempre, en `%LOCALAPPDATA%\Dexservatorio\respaldos`, o en `respaldos` dentro de la carpeta de `DEXSERVATORIO_DATOS`. `limpiar_demo.bat` conserva esta carpeta.
- **En la red:** solo si se define la variable de usuario `DEXSERVATORIO_RESPALDO_RED` con una ruta UNC, por ejemplo `\\NAS\respaldos\dexservatorio`.
  - La copia se envía en segundo plano, con un máximo de 5 s por intento.
  - Si el NAS está apagado o no responde, la copia local queda, el log avisa y las copias pendientes se reenvían en el respaldo siguiente.
  - En el NAS también se conservan las mismas cantidades de cada rotación (7, 7 y 12).
  - Lo que la copia al cerrar no alcanza a enviar en sus 3 s queda pendiente y se envía en el inicio siguiente.

## Configurar el NAS
1. **Carpeta compartida en el NAS:** crear una, por ejemplo `respaldos`, y una cuenta con permiso de lectura y escritura solo en esa carpeta, por ejemplo `dexservatorio`.
2. **Credencial en el Administrador de credenciales de Windows:** en el PC del tótem, con el mismo usuario que ejecuta la tarea programada, se ejecuta:
   ```
   cmdkey /add:NAS /user:NAS\dexservatorio /pass
   ```
   - `cmdkey` pide la clave sin mostrarla.
   - La clave no va en el repositorio, en la variable ni en ningún archivo de configuración.
   - Para revisarla se usa `cmdkey /list:NAS`. Para quitarla, `cmdkey /delete:NAS`.
3. **Variable de entorno del usuario,** porque la tarea programada no ve las de una consola:
   ```
   setx DEXSERVATORIO_RESPALDO_RED "\\NAS\respaldos\dexservatorio"
   ```
4. **Comprobar:** reiniciar el programa y buscar en `logs\supervisor.log` las líneas `respaldo: copia local inicio/... verificada` y `respaldo: enviadas a la red: ...`. Si aparece `no se pudo enviar a la red`, revisar el nombre del NAS, la credencial y los permisos de la carpeta.

## Restaurar
La restauración se hace con el programa detenido. Si detecta el puerto ocupado o un supervisor vivo, se niega a seguir.

```
.venv\Scripts\python.exe -m scripts.restaurar_respaldo --lista
.venv\Scripts\python.exe -m scripts.restaurar_respaldo
```

- **Qué copia elige:** sin opciones toma la copia más reciente, del equipo o de la red. Si esa no pasa la verificación, la salta y prueba con la anterior.
- **Opciones para elegir otra:**
  - `--origen local` o `--origen red`.
  - `--copia <carpeta>` para una copia en particular.
  - `--red <ruta UNC>` si la variable no está definida.
- **Confirmación:** muestra la copia elegida y la base actual, y pide escribir `SI`. Con `--si` no pregunta.
- **Antes de cambiar nada:** guarda la base actual (con `-wal` y `-shm`) y la semilla en `respaldos\antes_de_restaurar\<fecha>`. Esa carpeta no rota ni se borra sola.
- **Al arrancar después:** el programa no vuelve a cargar la semilla, así que la base restaurada queda como está.

## Equipo de reemplazo
1. Instalar el paquete de Windows y ejecutar `instalar_requisitos.bat`, como en `docs/instalacion.md`. El paquete trae una base nueva con las 6 especies y sin avistamientos.
2. Si las copias están en el NAS:
   - Guardar la credencial con `cmdkey`.
   - Definir `DEXSERVATORIO_RESPALDO_RED`.
   - Ejecutar `.venv\Scripts\python.exe -m scripts.restaurar_respaldo --origen red`.
3. Si las copias se llevan en un disco:
   - Copiar la carpeta de la copia.
   - Ejecutar `.venv\Scripts\python.exe -m scripts.restaurar_respaldo --copia <carpeta>`.
4. Configurar de nuevo el origen de la cámara con `.venv\Scripts\python.exe -m scripts.configurar_origen`. El origen cifrado con DPAPI solo se puede leer en el equipo y con el usuario que lo guardaron, por eso no se respalda.
5. Instalar la tarea programada (`scripts\instalar_tarea.ps1`, como administrador) o probar con `iniciar_demo.bat`.
6. Comprobar:
   - Se ve el video de la cámara.
   - `/estadisticas` muestra el historial restaurado.
   - `/admin` muestra las fichas editadas.
   - El log muestra la copia de inicio nueva.

## Qué se pierde
- **Sin ninguna copia:** se pierde todo el historial de avistamientos y todas las ediciones hechas en `/admin`.
  - Las fichas vuelven a los textos de la semilla que trae el paquete, que es la del repositorio y no incluye las ediciones de ese equipo.
- **Aun con copias:** se pierde lo posterior a la última copia.
  - Los avistamientos registrados desde la última copia: como máximo unas 6 horas, porque mientras el programa corre hay una copia cada 6 horas. Si se cerró con `detener_demo.bat`, la copia al cerrar deja todo hasta ese momento. Si se cortó la luz, se apagó Windows o se detuvo la tarea, se pierde lo posterior a la última copia, hasta 6 horas.
  - Una edición en `/admin` cuya copia no alcanzó a hacerse.
- **Siempre hay que configurar de nuevo:** el origen de la cámara, la tarea programada y las variables de entorno del equipo.
- **`limpiar_demo.bat`:** conserva la carpeta `respaldos`, pero borra el resto de la carpeta de datos. Si se borra a mano la carpeta de datos completa, se pierden también las copias locales.
