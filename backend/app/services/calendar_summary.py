import json
import logging
import os
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.models import ClientVisit

logger = logging.getLogger(__name__)

# Vercel AI Gateway speaks the OpenAI chat completions protocol. Everything can be overridden with
# environment variables so the provider or the model can change without touching the code.
DEFAULT_GATEWAY_URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
DEFAULT_MODEL = "anthropic/claude-haiku-4.5"

# How many months before the chosen one are compared in the summary.
PREVIOUS_MONTHS = 3

TYPE_LABELS = {
    "friday": "IA Friday",
    "workshop": "workshop",
    "hackathon": "hackathon",
    "visit": "visita de cliente",
    "other": "otro evento",
}

MONTH_NAMES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]

# Same workday as the calendar screen: 09:00 to 18:00 with lunch from 13:00 to 14:00.
WORKDAY_START = 9 * 60
WORKDAY_END = 18 * 60
LUNCH_START = 13 * 60
LUNCH_END = 14 * 60
WORKDAY_MINUTES = WORKDAY_END - WORKDAY_START - (LUNCH_END - LUNCH_START)

SECTION_TITLES = ("En una frase", "Cifras del mes", "Comparación con los meses anteriores", "A tener en cuenta")

SYSTEM_PROMPT = """Eres la asistente del AI Lab Chile. Escribes el resumen ejecutivo de un mes del calendario de eventos.
Recibes los datos del mes pedido ("mes_actual") y de los tres meses anteriores ("meses_anteriores", del más reciente
al más antiguo). Usa solo esos datos: no inventes cifras, nombres ni fechas, y no calcules nada por tu cuenta
(las diferencias ya vienen hechas).

Formato obligatorio, en español claro y ejecutivo, sin markdown, sin negritas y sin numeración. Escribe exactamente
estas cuatro secciones, en este orden, separadas por una línea en blanco. Cada título va solo en su línea:

En una frase
<una sola frase con la conclusión del mes, sin viñeta>

Cifras del mes
- <viñetas cortas: eventos confirmados, desglose por tipo, internos y externos, ocupación promedio, tentativas>

Comparación con los meses anteriores
- <una viñeta por cada mes anterior con sus eventos; si un mes no tiene eventos escribe que estuvo sin eventos;
  una viñeta final con la tendencia usando la diferencia entregada>

A tener en cuenta
- <viñetas con lo pendiente: tentativas por confirmar, clientes que visitan el laboratorio, meses sin eventos>

Distingue lo que ya ocurrió de lo que viene según el campo "hoy". Los eventos de tipo "workshop con cliente" son
workshops que se hacen con clientes (externos). Si el mes pedido no tiene eventos, dilo en la primera sección y en las
demás solo comenta la comparación. Cada viñeta empieza con "- " y no pasa de dos líneas."""


class SummaryUnavailable(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def today_in_chile() -> date:
    try:
        return datetime.now(ZoneInfo("America/Santiago")).date()
    except ZoneInfoNotFoundError:
        return date.today()


def add_months(day: date, delta: int) -> date:
    """First day of the month that is `delta` months away from the month of `day`."""
    index = day.year * 12 + (day.month - 1) + delta
    return date(index // 12, index % 12 + 1, 1)


def month_label(month_start: date) -> str:
    return f"{MONTH_NAMES[month_start.month - 1].capitalize()} {month_start.year}"


def type_label(visit: ClientVisit) -> str:
    # Events saved as "Otro" that happen with clients are client workshops, not internal sessions.
    if visit.event_type == "other" and not visit.is_internal:
        return "workshop con cliente"
    return TYPE_LABELS.get(visit.event_type, TYPE_LABELS["other"])


def describe(visit: ClientVisit) -> dict[str, str]:
    return {
        "nombre": visit.company_name,
        "fecha": visit.visit_date.isoformat(),
        "tipo": type_label(visit),
        "alcance": "interno" if visit.is_internal else "externo",
    }


def to_minutes(value: str) -> int:
    hours, minutes = value.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def day_occupancy(visits: list[ClientVisit]) -> int:
    """Percentage of the workday taken by the confirmed events of one day. Overlaps are not counted twice."""
    busy: set[int] = set()
    for visit in visits:
        start = max(to_minutes(visit.start_time), WORKDAY_START)
        end = min(to_minutes(visit.end_time), WORKDAY_END)
        busy.update(minute for minute in range(start, end) if not LUNCH_START <= minute < LUNCH_END)
    return round(len(busy) / WORKDAY_MINUTES * 100)


def build_facts(month_start: date, visits: list[ClientVisit], today: date | None = None) -> dict[str, Any]:
    """Counts for one month, computed in Python so the numbers the model reports are exact."""
    today = today or today_in_chile()
    confirmed = [visit for visit in visits if not visit.tentative]
    tentative = [visit for visit in visits if visit.tentative]

    by_type: dict[str, dict[str, int]] = {}
    for visit in confirmed:
        counts = by_type.setdefault(type_label(visit), {"realizados": 0, "por_realizar": 0})
        counts["realizados" if visit.visit_date < today else "por_realizar"] += 1

    days: dict[date, list[ClientVisit]] = {}
    for visit in confirmed:
        days.setdefault(visit.visit_date, []).append(visit)
    occupancy = [day_occupancy(items) for items in days.values()]

    return {
        "mes": month_label(month_start),
        "hoy": today.isoformat(),
        "sin_eventos": not visits,
        "eventos_confirmados": len(confirmed),
        "internos": sum(1 for visit in confirmed if visit.is_internal),
        "externos": sum(1 for visit in confirmed if not visit.is_internal),
        "por_tipo": by_type,
        "ocupacion_promedio_pct": round(sum(occupancy) / len(occupancy)) if occupancy else None,
        "clientes_externos": [describe(visit) for visit in confirmed if not visit.is_internal],
        "tentativos_por_confirmar": [describe(visit) for visit in tentative],
    }


def build_report(month_start: date, visits: list[ClientVisit], today: date | None = None) -> dict[str, Any]:
    """Facts of the chosen month plus the three months before it, with the exact change against the last one.

    `visits` may hold events from any month; each one is filed under the month it falls in.
    """
    today = today or today_in_chile()
    by_month: dict[date, list[ClientVisit]] = {}
    for visit in visits:
        by_month.setdefault(visit.visit_date.replace(day=1), []).append(visit)

    current = build_facts(month_start, by_month.get(month_start, []), today)
    previous = [
        build_facts(add_months(month_start, -offset), by_month.get(add_months(month_start, -offset), []), today)
        for offset in range(1, PREVIOUS_MONTHS + 1)
    ]
    change = current["eventos_confirmados"] - previous[0]["eventos_confirmados"]
    current["diferencia_eventos_vs_mes_anterior"] = change
    return {"mes_actual": current, "meses_anteriores": previous}


def get_config() -> tuple[str, str, str]:
    api_key = os.environ.get("SUMMARY_AI_API_KEY", "").strip() or os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    url = os.environ.get("SUMMARY_AI_URL", "").strip() or DEFAULT_GATEWAY_URL
    model = os.environ.get("SUMMARY_AI_MODEL", "").strip() or DEFAULT_MODEL
    return api_key, url, model


def is_local_database() -> bool:
    return os.environ.get("DATABASE_URL", "sqlite").startswith("sqlite")


def plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def events_text(facts: dict[str, Any]) -> str:
    return plural(facts["eventos_confirmados"], "evento confirmado", "eventos confirmados")


def demo_summary(report: dict[str, Any]) -> str:
    """Template text used only in local development, so the popup can be tried without an AI key.

    It follows the same four sections as the model's answer, so the screen and the voice reading can be checked too.
    """
    current = report["mes_actual"]
    previous = report["meses_anteriores"]
    total = current["eventos_confirmados"]
    change = current["diferencia_eventos_vs_mes_anterior"]

    if current["sin_eventos"]:
        headline = f"{current['mes']} no tiene eventos registrados."
    elif change > 0:
        headline = f"{current['mes']} tiene {plural(total, 'evento confirmado', 'eventos confirmados')}, {change} más que el mes anterior."
    elif change < 0:
        headline = f"{current['mes']} tiene {plural(total, 'evento confirmado', 'eventos confirmados')}, {-change} menos que el mes anterior."
    else:
        headline = f"{current['mes']} tiene {plural(total, 'evento confirmado', 'eventos confirmados')}, igual que el mes anterior."

    figures = [f"- {events_text(current)}."]
    for label, counts in current["por_tipo"].items():
        figures.append(f"- {counts['realizados'] + counts['por_realizar']} de tipo {label} ({counts['realizados']} realizados, {counts['por_realizar']} por realizar).")
    if total:
        figures.append(f"- {current['internos']} internos y {current['externos']} externos.")
    if current["ocupacion_promedio_pct"] is not None:
        figures.append(f"- Ocupación promedio de los días con eventos: {current['ocupacion_promedio_pct']} %.")
    if not total:
        figures.append("- Sin eventos confirmados este mes.")

    comparison = [
        f"- {facts['mes']}: " + ("sin eventos." if facts["sin_eventos"] else f"{events_text(facts)}.") for facts in previous
    ]

    notes = []
    tentative = len(current["tentativos_por_confirmar"])
    if tentative:
        notes.append(f"- {plural(tentative, 'sesión tentativa', 'sesiones tentativas')} por confirmar.")
    clients = sorted({visit["nombre"] for visit in current["clientes_externos"]})
    if clients:
        notes.append("- Clientes que visitan el laboratorio: " + ", ".join(clients) + ".")
    empty = [facts["mes"] for facts in previous if facts["sin_eventos"]]
    if empty:
        notes.append("- Meses anteriores sin eventos: " + ", ".join(empty) + ".")
    if not notes:
        notes.append("- Nada pendiente por ahora.")

    sections = [
        (SECTION_TITLES[0], ["Modo demostración, sin IA: " + headline]),
        (SECTION_TITLES[1], figures),
        (SECTION_TITLES[2], comparison),
        (SECTION_TITLES[3], notes),
    ]
    return "\n\n".join("\n".join([title, *lines]) for title, lines in sections)


def generate_summary(report: dict[str, Any]) -> str:
    api_key, url, model = get_config()
    if not api_key:
        # Local development (SQLite) has no gateway key, so it gets a plain demo text to try the screen.
        # Production (any other database) keeps answering 503 until the key is configured.
        if is_local_database():
            return demo_summary(report)
        raise SummaryUnavailable(503, "AI summary is not configured")

    body = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Datos en JSON:\n" + json.dumps(report, ensure_ascii=False)},
        ],
    }
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, json=body, headers={"Authorization": f"Bearer {api_key}"})
            response.raise_for_status()
            text = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as error:
        # The key and the prompt are never logged, only the status and the start of the provider's answer.
        logger.warning("AI summary failed: model=%s status=%s body=%s", model, error.response.status_code, error.response.text[:300])
        raise SummaryUnavailable(502, "AI summary failed")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        logger.warning("AI summary failed: model=%s error=%s: %s", model, type(error).__name__, str(error)[:300])
        raise SummaryUnavailable(502, "AI summary failed")

    text = (text or "").strip()
    if not text:
        raise SummaryUnavailable(502, "AI summary failed")
    return text
