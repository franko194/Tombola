import json
from datetime import date

import httpx
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, create_session_token
from app.database import Base, engine, init_db
from app.main import app
from app.models import ClientVisit
from app.services import calendar_summary
from app.services.calendar_summary import build_facts

ORGANIZER = "organizador@example.com"


def setup_function():
    Base.metadata.drop_all(bind=engine)
    init_db()


def organizer_client() -> TestClient:
    client = TestClient(app)
    client.cookies.set(COOKIE_NAME, create_session_token(ORGANIZER))
    return client


def create_event(client: TestClient, name: str, day: str, **extra) -> dict:
    response = client.post("/clients", json={"company_name": name, "visit_date": day, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def mock_gateway(monkeypatch, handler) -> None:
    real_client = httpx.Client
    monkeypatch.setattr("app.services.calendar_summary.httpx.Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))


def test_event_type_defaults_to_other_and_is_validated():
    client = organizer_client()
    created = create_event(client, "Reunión", "2026-11-18")
    assert created["event_type"] == "other"

    edited = client.patch(f"/clients/{created['id']}", json={"event_type": "workshop"}).json()
    assert edited["event_type"] == "workshop"
    assert client.post("/clients", json={"company_name": "X", "visit_date": "2026-11-18", "event_type": "party"}).status_code == 422


def test_facts_count_events_by_type_and_split_done_from_upcoming():
    def event(name, day, event_type, internal=True, tentative=False):
        return ClientVisit(company_name=name, visit_date=date.fromisoformat(day), is_internal=internal, tentative=tentative, event_type=event_type)

    visits = [
        event("Friday 6", "2026-11-06", "friday"),
        event("Friday 13", "2026-11-13", "friday"),
        event("Friday 20", "2026-11-20", "friday"),
        event("Workshop A", "2026-11-04", "workshop"),
        event("DCV", "2026-11-10", "visit", internal=False),
        event("Posible workshop", "2026-11-25", "workshop", tentative=True),
    ]
    facts = build_facts(date(2026, 11, 1), visits, today=date(2026, 11, 12))

    assert facts["eventos_confirmados"] == 5
    assert (facts["internos"], facts["externos"]) == (4, 1)
    assert facts["por_tipo"]["IA Friday"] == {"realizados": 1, "por_realizar": 2}
    assert facts["por_tipo"]["workshop"] == {"realizados": 1, "por_realizar": 0}
    assert [item["nombre"] for item in facts["clientes_externos"]] == ["DCV"]
    # Tentative events never count as confirmed.
    assert [item["nombre"] for item in facts["tentativos_por_confirmar"]] == ["Posible workshop"]


def test_summary_needs_login_and_configuration(monkeypatch):
    monkeypatch.delenv("SUMMARY_AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://production")

    assert TestClient(app).post("/clients/summary", json={"month": "2026-11"}).status_code == 401
    response = organizer_client().post("/clients/summary", json={"month": "2026-11"})
    assert response.status_code == 503
    assert response.json()["detail"] == "AI summary is not configured"
    assert organizer_client().post("/clients/summary", json={"month": "bad"}).status_code == 422


def test_summary_sends_the_facts_to_the_model_and_returns_its_text(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "test-key")
    monkeypatch.delenv("SUMMARY_AI_API_KEY", raising=False)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["prompt"] = json.loads(request.content)["messages"][1]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "  Este mes hubo un workshop.  "}}]})

    mock_gateway(monkeypatch, handler)
    client = organizer_client()
    create_event(client, "Taller de agentes", "2026-11-18", event_type="workshop", is_internal=True)

    response = client.post("/clients/summary", json={"month": "2026-11"})

    assert response.status_code == 200
    assert response.json() == {"summary": "Este mes hubo un workshop."}
    assert seen["auth"] == "Bearer test-key"
    assert '"eventos_confirmados": 1' in seen["prompt"]
    assert '"workshop": {"realizados"' in seen["prompt"]


def test_summary_reports_provider_failures(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "test-key")
    mock_gateway(monkeypatch, lambda request: httpx.Response(401, json={"error": "bad key"}))

    response = organizer_client().post("/clients/summary", json={"month": "2026-11"})

    assert response.status_code == 502
    assert response.json()["detail"] == "AI summary failed"


def test_local_database_without_key_returns_a_demo_summary(monkeypatch):
    monkeypatch.delenv("SUMMARY_AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    facts = {
        "eventos_confirmados": 2,
        "por_tipo": {"workshop": {"realizados": 1, "por_realizar": 1}},
        "tentativos_por_confirmar": [{"nombre": "X"}],
        "clientes_externos": [],
    }
    text = calendar_summary.generate_summary(facts)
    assert text.startswith("Modo demostración")
    assert "2 eventos confirmados" in text and "2 workshops" in text and "1 sesión tentativa" in text
