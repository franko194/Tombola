import json
import os
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.models import ClientVisit

# Vercel AI Gateway speaks the OpenAI chat completions protocol. Everything can be overridden with
# environment variables so the provider or the model can change without touching the code.
DEFAULT_GATEWAY_URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
DEFAULT_MODEL = "anthropic/claude-haiku-4.5"

TYPE_LABELS = {
    "friday": "IA Friday",
    "workshop": "workshop",
    "hackathon": "hackathon",
    "visit": "visita de cliente",
    "other": "otro evento",
}

SYSTEM_PROMPT = """Eres la asistente del AI Lab Chile. Escribes el resumen ejecutivo mensual del calendario de eventos.
Reglas:
- Usa solo los datos entregados. No inventes cifras, nombres ni fechas.
- Español claro y ejecutivo, en 4 a 6 frases corridas, sin listas ni títulos ni markdown.
- Distingue lo que ya ocurrió de lo que viene, según el campo "hoy".
- Menciona los eventos por tipo (por ejemplo cuántos workshops y cuántos IA Friday), las posibles sesiones tentativas
  por confirmar y los clientes que visitan el laboratorio.
- Si el mes no tiene eventos, dilo en una sola frase."""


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


def describe(visit: ClientVisit) -> dict[str, str]:
    return {
        "nombre": visit.company_name,
        "fecha": visit.visit_date.isoformat(),
        "tipo": TYPE_LABELS.get(visit.event_type, TYPE_LABELS["other"]),
        "alcance": "interno" if visit.is_internal else "externo",
    }


def build_facts(month_start: date, visits: list[ClientVisit], today: date | None = None) -> dict[str, Any]:
    """Counts for one month, computed in Python so the numbers the model reports are exact."""
    today = today or today_in_chile()
    confirmed = [visit for visit in visits if not visit.tentative]
    tentative = [visit for visit in visits if visit.tentative]

    by_type: dict[str, dict[str, int]] = {}
    for visit in confirmed:
        label = TYPE_LABELS.get(visit.event_type, TYPE_LABELS["other"])
        counts = by_type.setdefault(label, {"realizados": 0, "por_realizar": 0})
        counts["realizados" if visit.visit_date < today else "por_realizar"] += 1

    return {
        "mes": month_start.strftime("%Y-%m"),
        "hoy": today.isoformat(),
        "eventos_confirmados": len(confirmed),
        "internos": sum(1 for visit in confirmed if visit.is_internal),
        "externos": sum(1 for visit in confirmed if not visit.is_internal),
        "por_tipo": by_type,
        "clientes_externos": [describe(visit) for visit in confirmed if not visit.is_internal],
        "tentativos_por_confirmar": [describe(visit) for visit in tentative],
    }


def get_config() -> tuple[str, str, str]:
    api_key = os.environ.get("SUMMARY_AI_API_KEY", "").strip() or os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    url = os.environ.get("SUMMARY_AI_URL", "").strip() or DEFAULT_GATEWAY_URL
    model = os.environ.get("SUMMARY_AI_MODEL", "").strip() or DEFAULT_MODEL
    return api_key, url, model


def is_local_database() -> bool:
    return os.environ.get("DATABASE_URL", "sqlite").startswith("sqlite")


def plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def demo_summary(facts: dict[str, Any]) -> str:
    """Template text used only in local development, so the popup can be tried without an AI key."""
    prefix = "Modo demostración, sin IA: "
    total = facts["eventos_confirmados"]
    if total == 0 and not facts["tentativos_por_confirmar"]:
        return prefix + "este mes no tiene eventos registrados."
    parts = [f"este mes hay {plural(total, 'evento confirmado', 'eventos confirmados')}"]
    kinds = [
        f"{plural(counts['realizados'] + counts['por_realizar'], label, label + 's' if not label.endswith('s') else label)}"
        for label, counts in facts["por_tipo"].items()
    ]
    if kinds:
        parts[0] += " (" + ", ".join(kinds) + ")"
    parts[0] += "."
    tentative = len(facts["tentativos_por_confirmar"])
    if tentative:
        parts.append(f"Hay {plural(tentative, 'sesión tentativa', 'sesiones tentativas')} por confirmar.")
    clients = sorted({visit["nombre"] for visit in facts["clientes_externos"]})
    if clients:
        parts.append("Visitan el laboratorio: " + ", ".join(clients) + ".")
    return prefix + " ".join(parts)


def generate_summary(facts: dict[str, Any]) -> str:
    api_key, url, model = get_config()
    if not api_key:
        # Local development (SQLite) has no gateway key, so it gets a plain demo text to try the screen.
        # Production (any other database) keeps answering 503 until the key is configured.
        if is_local_database():
            return demo_summary(facts)
        raise SummaryUnavailable(503, "AI summary is not configured")

    body = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Datos del mes en JSON:\n" + json.dumps(facts, ensure_ascii=False)},
        ],
    }
    try:
        with httpx.Client(timeout=45.0) as client:
            response = client.post(url, json=body, headers={"Authorization": f"Bearer {api_key}"})
            response.raise_for_status()
            text = response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        raise SummaryUnavailable(502, "AI summary failed")

    text = (text or "").strip()
    if not text:
        raise SummaryUnavailable(502, "AI summary failed")
    return text
