# Guia de operacion

Esta guia es para quien administra la app: organizadores, jurados y datos. Para instalar el proyecto en tu PC, ver el [README](../README.md).

## Primer despliegue

Checklist para dejar la app lista en Vercel con Neon:

- [ ] Base de datos PostgreSQL creada en Neon.
- [ ] `DATABASE_URL`, `SESSION_SECRET`, `ORGANIZER_EMAILS`, `PUBLIC_APP_URL` y `VITE_PUBLIC_APP_URL` configuradas en Vercel.
- [ ] Redespliegue hecho despues de configurar las variables.
- [ ] `https://tu-dominio.vercel.app/api/health/db` responde `"dialect":"postgresql"`.
- [ ] Contrasena fijada para cada organizador.
- [ ] Inicio de sesion probado en el dominio de produccion.

## Crear o cambiar la contrasena de un organizador

Desde `backend/`, con `DATABASE_URL` apuntando a la base que usa la app (Neon en produccion):

```bash
python -m app.set_organizer_password correo@ejemplo.com
```

El comando pide la contrasena dos veces (minimo 8 caracteres). Si el correo no existe en la tabla, lo crea. Sirve tanto para dar acceso nuevo como para resetear una contrasena olvidada.

Tambien puedes revisar la tabla en la consola de Neon:

```sql
SELECT email, active, password_hash IS NOT NULL AS tiene_contrasena FROM organizers ORDER BY email;
```

## Administrar organizadores desde la web

Los administradores no necesitan la consola. En el menú (☰) de la esquina superior izquierda, **Organizadores** abre la pantalla de administración, que solo ven los administradores. Desde ahí pueden:

- Crear un organizador con su correo y una contraseña inicial de al menos 8 caracteres, y darle el rol de administrador si hace falta. La contraseña inicial se comparte por un canal privado.
- Cambiar la contraseña de otra persona, por ejemplo si la olvidó.
- Dar o quitar el rol de administrador, y activar o desactivar cuentas.

Un administrador no puede desactivarse ni quitarse el rol a sí mismo, así que siempre queda al menos uno. Cualquier administrador puede gestionar a los demás.

El primer administrador se crea una sola vez con el comando de arriba y la opción `--admin`:

```bash
python -m app.set_organizer_password correo@ejemplo.com --admin
```

## Seguridad del inicio de sesion

- Despues de 5 intentos fallidos con el mismo correo, el inicio de sesion se bloquea 15 minutos para ese correo, incluso con la contrasena correcta. Un inicio de sesion correcto reinicia la cuenta. Los intentos fallidos se guardan en la tabla `login_failures`.
- Si alguien queda bloqueado y no quiere esperar, se libera en la consola de Neon:

  ```sql
  DELETE FROM login_failures WHERE email = 'correo@ejemplo.com';
  ```

- Cuando la sesion de 12 horas expira, la app vuelve al inicio de sesion con el aviso "Tu sesión expiró".

## Quitar o restaurar el acceso

El acceso se revisa en cada peticion, asi que el cambio surte efecto de inmediato:

```sql
-- Quitar acceso
UPDATE organizers SET active = false WHERE email = 'correo@ejemplo.com';

-- Restaurar acceso
UPDATE organizers SET active = true WHERE email = 'correo@ejemplo.com';
```

`ORGANIZER_EMAILS` solo agrega correos que falten al iniciar la API. No quita ni reactiva organizadores existentes.

## Preparar una sesion de IA Friday

1. Entra con tu correo y contrasena.
2. En **Sesiones**, crea la sesion con nombre y fecha. Para encontrar una sesion anterior, usa el buscador del historial (por nombre o fecha; no distingue mayusculas ni acentos).
3. En **Participantes**, agrega personas a mano o importa un CSV. La importacion reemplaza toda la lista.
4. En **Casos**, carga los casos de uso de la sesion.
5. En **Equipos**, elige el numero de equipos y genera el balance.
6. En **Tombola**, reparte los casos.
7. En **Evaluacion**, abre la votacion y comparte el QR de jurados.
8. En **Resultados**, muestra el ranking en la pantalla compartida y marca la sesion como completada.

Cada vez que reemplazas equipos o casos ya sorteados, la app guarda una copia en **Historial**, donde puedes agregar una nota o eliminar el registro.

## Jurados

- Los jurados no tienen cuenta. Escanean el QR de la sesion, que abre `/judge/{token}`, y escriben su nombre.
- Al identificarse, la app les entrega un token que queda guardado en su navegador. Sus votos solo se aceptan con ese token.
- Si un jurado vuelve a identificarse con el mismo nombre desde otro dispositivo, el token anterior deja de funcionar. El jurado puede usar el boton "No soy [nombre]" para cambiar de identidad en el mismo navegador.
- El QR debe apuntar a la URL de produccion. Si aparece la advertencia de `localhost`, configura `VITE_PUBLIC_APP_URL` o abre la app desde el dominio de Vercel.
- Si alguien escribe un nombre que ya esta registrado en la sesion (sin importar mayusculas ni tildes: "José" y "jose" son el mismo), la app pregunta si es la misma persona (por ejemplo, cambio de celular). Quien no lo es debe agregar su apellido; asi dos personas con el mismo nombre no se pisan.
- Los jurados pueden registrarse antes y durante la votacion: abrir la votacion no cierra el registro. En la pantalla de Evaluacion, bajo el QR, ves cuantos jurados hay registrados y cuantos ya votaron todos los equipos.

Como vota un jurado desde el celular:

1. Escanea el QR y escribe su nombre.
2. Elige un equipo (cada uno muestra su caso) y toca un numero del 1 al 5 en cada criterio. Cada nota muestra su etiqueta: 1 Muy mal, 2 Insuficiente, 3 Aceptable, 4 Bueno, 5 Muy bueno.
3. Puede dejar un comentario opcional y pulsa **Guardar voto**. La pantalla avanza sola al siguiente equipo sin votar y muestra "X de N votados".
4. Mientras la votacion siga abierta puede volver a un equipo y pulsar **Actualizar voto**.

Los criterios por defecto (Presentación y comunicación, Usabilidad y diseño, Innovación, Impacto y relevancia, Calidad técnica) se guardan en español. Al arrancar, la API renombra los criterios que se crearon antes en inglés; los votos no se pierden porque dependen del id del criterio.

Otros detalles: si el jurado se registra antes de que abras la votacion, su pantalla se actualiza sola al abrirla o cerrarla. Lo que puntua y no guarda se conserva al cambiar de equipo o recargar la pagina. Los comentarios se guardan en la tabla `team_scores` (columna `comment`), una vez por criterio, y el reporte los cuenta una sola vez por jurado y equipo.

## Calendario de eventos

En el menú (☰), **Calendario de eventos** muestra los eventos del mes de lunes a viernes, con los feriados de Chile marcados. Cada evento tiene nombre, fecha, hora de inicio y término, tipo (interno o externo, con un interruptor), si es tentativo, contacto y notas.

- Los viernes de IA Friday no vienen marcados: se agregan a mano cada mes como eventos internos.
- Cada día con eventos muestra el porcentaje de ocupación de la jornada (9:00 a 18:00 con una hora de almuerzo, 8 horas). Los eventos tentativos no cuentan.
- **Resumen con IA:** el botón **Generar resumen con IA**, sobre la grilla, redacta un párrafo del mes que se está viendo, por ejemplo cuántos IA Fridays y workshops hubo o quedan y qué tentativos faltan por confirmar. Los números los calcula la app (no la IA). El panel del resultado tiene **Escuchar** (lo lee en voz alta con el navegador), **Copiar** y cerrar. Cada evento tiene un **Tipo de evento** (IA Friday, Workshop, Hackathon, Visita de cliente u Otro); los eventos antiguos quedan como Otro hasta que se editen. Requiere la variable `AI_GATEWAY_API_KEY` (clave del AI Gateway de Vercel) en Vercel y un redespliegue; sin ella el botón muestra un aviso. Opcionales: `SUMMARY_AI_MODEL` (por defecto `anthropic/claude-haiku-4.5`), `SUMMARY_AI_URL` y `SUMMARY_AI_API_KEY`. El resultado es un resumen ejecutivo en cuatro secciones (En una frase, Cifras del mes, Comparación con los meses anteriores, A tener en cuenta) que compara el mes con los 3 anteriores y menciona los meses sin eventos; los eventos de tipo Otro con clientes externos se cuentan como "workshop con cliente". Se muestra en una ventana emergente y se puede leer en voz alta. Sin clave y con SQLite (local) devuelve un texto de demostración marcado "Modo demostración, sin IA"; en producción sin clave responde 503.
- Los feriados están en `frontend/src/lib/calendar.ts` (2026 a 2030). Hay que ampliar la lista antes de que termine 2030 y revisarla si cambia alguna ley de feriados.

Este calendario es independiente de las sesiones: los eventos no aparecen en el historial de sorteos ni en los equipos.

## Historial de sorteos

Se guarda una copia cuando se reemplaza o elimina algo que ya estaba sorteado:

| Motivo | Cuando ocurre |
| --- | --- |
| Se importo la lista de participantes | Al importar un CSV o Excel |
| Se edito o elimino un participante | Al cambiar la lista con equipos ya generados |
| Se regeneraron los equipos | Al volver a generar equipos |
| Se editaron equipos a mano | Al cambiar los equipos manualmente |
| Se volvio a sortear los casos | Al repetir el sorteo de casos |
| Se elimino la sesion | Al borrar una sesion |

Las entradas se consultan en la API con `GET /sessions/{id}/draw-history`.

## Solucion de problemas

| Sintoma | Causa probable | Que hacer |
| --- | --- |
| Vuelve a aparecer la pantalla de inicio | La sesion expiro (12 horas) o la cuenta fue desactivada | Vuelve a iniciar sesion. Si no entra, revisa `active` en `organizers`. |
| "Correo o contraseña incorrectos" | Contraseña mal escrita o organizador sin contraseña | Un administrador puede cambiarla desde **Organizadores**, o ejecuta `python -m app.set_organizer_password correo`. |
| "Demasiados intentos fallidos" al iniciar sesion | 5 intentos fallidos con ese correo en 15 minutos | Esperar 15 minutos, o borrar sus filas de `login_failures` (ver Seguridad del inicio de sesion). |
| Error 503 al iniciar sesion | Falta `SESSION_SECRET` en el entorno | Configurala en Vercel y redespliega. |
| Un jurado ve "El registro de jurados cerró" | Base con un registro cerrado de una version anterior | Pulsa **Cerrar evaluacion** y luego **Reabrir evaluacion**: el registro vuelve a abrirse. |
| `/api/health/db` responde SQLite | Falta `DATABASE_URL` en Vercel | Configurala y redespliega. |
| Los datos desaparecen al redesplegar | La app esta usando SQLite temporal | Configura `DATABASE_URL` con Neon. |
| El QR no abre en el celular | El QR apunta a `localhost` | Configura `VITE_PUBLIC_APP_URL` o usa la URL de Vercel. |
| En Windows, la API no levanta en el puerto 8002 | Un proceso anterior sigue usando el puerto | Cierra ese proceso o reinicia el equipo. |
