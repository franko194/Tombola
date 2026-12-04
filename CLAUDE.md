# IA Friday Tombola: contexto para Claude Code

Lee esto primero en una sesión nueva. Resume lo que no se deduce del código. La documentación de uso está en [README.md](README.md), [docs/operacion.md](docs/operacion.md) y [docs/arquitectura.md](docs/arquitectura.md).

## Qué es

Aplicación web en español para las sesiones semanales internas "IA Friday": participantes con nivel de IA, equipos balanceados, tómbola que reparte casos de uso, jurados que votan desde el celular entrando por QR, historial de sorteos y calendario de visitas de clientes. Solo los organizadores inician sesión; los jurados son públicos y entran por su QR.

- Repositorio: https://github.com/franko194/Tombola (rama `main`).
- Producción: https://tombola-rust.vercel.app (Vercel) con Neon PostgreSQL (proyecto `tombola`, rama `production`, base `neondb`).
- Tags: `v0-original` (versión anterior a las mejoras, para volver atrás si algo falla) y `v1` (versión con login propio). `v1` se movió a mano al commit más reciente cuando el usuario lo pidió.

## Stack y comandos

- Backend: Python 3.12, FastAPI, SQLAlchemy 2 (`autoflush=False`), Pydantic 2. Frontend: React 19, TypeScript, Vite 6, TailwindCSS 3, lucide-react.
- El venv `backend/.venv` se creó con `uv` (`~/.local/bin/uv.exe`) y no trae `pip`. Para instalar: `uv pip install -p .venv/Scripts/python.exe -r requirements-dev.txt`.
- Desde `backend/`: `python -m pytest`, `python -m ruff check app tests`, y la API con `python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload`.
- Desde `frontend/`: `npm run dev` (puerto 5173, proxy `/api` al puerto `BACKEND_PORT`, por defecto 8002), `npx tsc --noEmit -p .` y `npm run build`.
- Sin `DATABASE_URL` se usa SQLite en `backend/data/ia_friday.db` (ignorado por git).

## Cómo está armado (lo no obvio)

- Acceso de organizadores: correo y contraseña. Hash `scrypt` en `organizers.password_hash`, cookie firmada `ia_friday_organizer` (12 h) con `SESSION_SECRET`. `require_organizer` revisa `active` en cada petición. Hay rol administrador (`is_admin`) y la pantalla **Organizadores** (menú ☰) permite a cualquier admin crear usuarios, cambiar contraseñas y activar o desactivar cuentas. El primer admin se crea con `python -m app.set_organizer_password correo --admin`.
- Jurados: sin cuenta. Al identificarse reciben un `vote_token` que se guarda hasheado en `judge_vote_tokens` y viaja en la cabecera `X-Judge-Token`. Identificarse otra vez con el mismo nombre revoca el token anterior; por eso el backend exige `confirm_existing` (responde 409 "Judge name already registered" si no viene).
- Registro de jurados: `session_evaluations.registration_open` (por defecto verdadero). Abrir la votación lo deja en verdadero (los jurados se registran antes y durante la votación); la pantalla ya no tiene interruptor, el endpoint `POST /sessions/{id}/evaluation/registration` queda solo por API. Quien ya estaba registrado puede volver a entrar aunque esté cerrado.
- Los votos viven en `team_scores`: una fila por sesión, jurado, equipo y criterio, con `score` y `comment`. El mismo comentario se copia en cada fila de criterio, y el reporte lo cuenta una vez por jurado y equipo (`services/evaluation_reports.py`). Los votos NO están en `sessions`.
- Límite de intentos de login: tras 5 fallos en 15 minutos con el mismo correo, `POST /auth/login` responde 429 (tabla `login_failures`, en la base y no en memoria porque Vercel no comparte memoria entre instancias). Un login correcto reinicia el contador. Para liberar a alguien: `DELETE FROM login_failures WHERE email = '...'` en Neon.
- Nombres de jurados: se comparan sin mayúsculas ni tildes (`internal_judge_email`). `legacy_internal_judge_email` conserva a quienes se registraron antes con la fórmula anterior.
- Los criterios por defecto se guardan en español (`DEFAULT_CRITERIA` en `routers/evaluation.py`). `migrate_criteria_names()` en `database.py` renombra al arrancar los que quedaron en inglés.
- Migraciones: `create_all` no agrega columnas a tablas existentes. Toda columna nueva en un modelo debe agregarse también en `migrate_added_columns()` (`database.py`) y tener una prueba en `tests/test_migrations.py`, o producción (Neon) fallará con 500.
- Errores de la API: el backend responde en inglés y `frontend/src/api/errors.ts` los traduce al español. Mensaje nuevo en el backend = entrada nueva en ese mapa. `api()` lanza `ApiError` con `status`.
- Ventanas de confirmación y formularios: `components/Dialogs.tsx` (`useDialogs().confirm` y `.form`). No uses `prompt()` ni `confirm()` nativos: el navegador integrado de Claude Desktop no soporta `prompt()`.
- Campos de contraseña: `components/PasswordInput.tsx` (ojo para mostrar u ocultar).

## Despliegue (Vercel + Neon)

- Vercel despliega `main` automáticamente a producción. Un push a `main` es una publicación real.
- `api/index.py` monta el backend en `/api` y sirve `frontend/dist`. El `requirements.txt` de la raíz debe ser una lista plana, sin `-r` ni referencias a `pyproject.toml` (eso rompió el despliegue una vez).
- Variables en Vercel: `DATABASE_URL`, `SESSION_SECRET`, `ORGANIZER_EMAILS`, `PUBLIC_APP_URL`, `VITE_PUBLIC_APP_URL` y, para el resumen con IA, `AI_GATEWAY_API_KEY`. Tras cambiarlas hay que redesplegar.
- Verifica la base con `https://tombola-rust.vercel.app/api/health/db`: debe decir `postgresql`.
- Solo existe el proyecto `tombola`. Los proyectos duplicados `tombola-a8p3` y `tombola-yhcx` (sin `DATABASE_URL`, con SQLite temporal) se borraron el 2026-11-05. Si vuelve a aparecer otro proyecto conectado al repo sin `DATABASE_URL`, pierde los datos al redesplegar.

## Reglas de trabajo con este usuario

- Seguridad: no pidas ni aceptes `DATABASE_URL`, contraseñas ni tokens en el chat. El usuario pegó una vez la cadena de Neon con la contraseña; se rotó. No crees cuentas por defecto (por ejemplo admin/admin) en producción. Para consultar producción, el usuario ejecuta SQL en el editor de Neon y te pega el resultado.
- Git: no hagas commit, push, mover tags ni force-push sin que el usuario lo pida expresamente. Los mensajes de commit van en inglés.
- El usuario habla español y no es experto en Neon ni Git Bash: da pasos concretos, un comando por bloque, y di en qué terminal ejecutarlo (los comandos de `backend/` se corren en Git Bash).
- Todo el texto visible va en español correcto, con tildes y signos de apertura. El código y los comentarios van en inglés.
- Los archivos del repo usan finales de línea CRLF (Windows). Si una edición de varias líneas falla por eso, edita línea a línea o normaliza con un script que conserve los finales.
- Para probar en el navegador sin tocar los datos del usuario, usa una base SQLite temporal (`DATABASE_URL=sqlite:///...`) y bórrala al terminar.

## Estado al 2026-12-04

Hecho y verificado (72 pruebas, lint y build en verde): login propio, administración de organizadores, menú ☰ con botón Volver, calendario de eventos (lunes a viernes, feriados de Chile en `frontend/src/lib/calendar.ts`, interno/externo, tentativos como notas al lado izquierdo, porcentaje de ocupación sobre 8 h, horario sugerido en días ocupados, botón "Generar resumen con IA" (ventana emergente, resumen ejecutivo en 4 secciones con los 3 meses anteriores, lectura en voz alta, solo IA, sin resumen de reglas; sin clave y con SQLite devuelve un texto "Modo demostración, sin IA" solo para probar en local; `POST /clients/summary`, `services/calendar_summary.py`: la app calcula los datos y el modelo solo los redacta; usa el AI Gateway de Vercel con `AI_GATEWAY_API_KEY`, y campo `event_type` por evento; "ERGO" y "Argo AI" se consultaron pero no existen en Vercel, se eligió el AI Gateway), paleta institucional `inst` en `tailwind.config.js` con colores provisorios), marca "AI Lab Chile", registro de jurados siempre abierto sin interruptor, botones Actualizar y Abrir votación bajo el QR, rediseño de votación para celular, ventanas propias, buscador de sesiones, criterios en español, límite de intentos de login y nombres de jurados sin tildes.

Producción: Vercel despliega `main` solo; el tag `v1` sigue en `4882554`. Al desplegar la tanda del calendario, las 3 visitas antiguas de Neon (Banchile, DCV, Entel) quedan como externas, confirmadas y de 09:00 a 18:00 (100 % de ocupación); se ajustan con Editar. La lista de feriados cubre 2026 a 2030 (2028 a 2030 se calcularon con las reglas legales: Semana Santa, solsticio de junio, San Pedro y Encuentro de Dos Mundos al lunes más cercano, puentes de Fiestas Patrias y Evangélicas; las reglas reproducen exactamente 2026 y 2027). Hay que ampliarla antes de 2031 y contrastarla con el calendario oficial.

Pendiente:
- Resumen con IA en producción: usa Amazon Ergo vía el AI Gateway de Vercel (`SUMMARY_AI_MODEL=amazon/ergo-1.0`, clave `AI_GATEWAY_API_KEY`, ambas en Production). Ergo no tiene plan gratis propio: se paga del crédito de $5 al mes de Vercel, que exige un método de pago guardado; cada resumen cuesta menos de un centavo y tarda unos 10 s. Si sale "aún no está configurado", el nombre de la variable está mal escrito (una vez quedó `AI_GATEWAY_API_KE`); si sale "No pudimos generar", mira los logs de Vercel (`AI summary failed`, con el estado de la respuesta).
- Reemplazar los colores `inst` por los hex oficiales de TCS si el usuario los entrega, y extender la paleta al resto de la app.
- Ideas futuras: bloqueo de login también por IP (hoy es solo por correo), avisos de éxito que se cierren solos en más pantallas, vista de agenda para celular en el calendario.
