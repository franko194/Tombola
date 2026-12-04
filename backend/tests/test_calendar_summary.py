import json
from datetime import date

import httpx
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, create_session_token
from app.database import Base, engine, init_db
from app.main import app
from app.models import ClientVisit
from app.services import calendar_summary
from app.services.calendar_summary import add_months, build_facts, build_report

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
    assert '"meses_anteriores"' in seen["prompt"]


def test_summary_reports_provider_failures(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "test-key")
    mock_gateway(monkeypatch, lambda request: httpx.Response(401, json={"error": "bad key"}))

    response = organizer_client().post("/clients/summary", json={"month": "2026-11"})

    assert response.status_code == 502
    assert response.json()["detail"] == "AI summary failed"


def event(name, day, event_type="other", internal=True, tentative=False, start="09:00", end="18:00"):
    return ClientVisit(
        company_name=name,
        visit_date=date.fromisoformat(day),
        is_internal=internal,
        tentative=tentative,
        event_type=event_type,
        start_time=start,
        end_time=end,
    )


def test_add_months_crosses_years():
    assert add_months(date(2026, 1, 15), -1) == date(2025, 12, 1)
    assert add_months(date(2026, 11, 3), -3) == date(2026, 8, 1)
    assert add_months(date(2026, 11, 3), 2) == date(2027, 1, 1)


def test_external_other_events_are_client_workshops_and_occupancy_is_computed():
    facts = build_facts(
        date(2026, 11, 1),
        [event("Banchile", "2026-11-10", internal=False), event("Reunión", "2026-11-11", internal=True, start="09:00", end="10:30")],
        today=date(2026, 11, 20),
    )

    assert facts["por_tipo"]["workshop con cliente"] == {"realizados": 1, "por_realizar": 0}
    assert facts["por_tipo"]["otro evento"] == {"realizados": 1, "por_realizar": 0}
    assert facts["clientes_externos"][0]["tipo"] == "workshop con cliente"
    # A full day (lunch excluded) is 100 % and 1.5 hours of a 8 hour day is 19 %, so the average is 59 or 60.
    assert facts["ocupacion_promedio_pct"] in (59, 60)


def test_report_compares_three_previous_months_and_flags_empty_ones():
    visits = [
        event("A", "2026-11-05", "friday"),
        event("B", "2026-11-12", "friday"),
        event("C", "2026-11-19", "workshop"),
        event("D", "2026-10-02", "friday"),
        event("E", "2026-08-07", "friday"),
        event("Antiguo", "2026-07-03", "friday"),
    ]
    report = build_report(date(2026, 11, 1), visits, today=date(2026, 11, 30))

    assert report["mes_actual"]["mes"] == "Noviembre 2026"
    assert report["mes_actual"]["diferencia_eventos_vs_mes_anterior"] == 2
    assert [(m["mes"], m["eventos_confirmados"], m["sin_eventos"]) for m in report["meses_anteriores"]] == [
        ("Octubre 2026", 1, False),
        ("Septiembre 2026", 0, True),
        ("Agosto 2026", 1, False),
    ]


def test_summary_endpoint_sends_previous_months_to_the_model(monkeypatch):
    monkeypatch.setenv("AI_GATEWAY_API_KEY", "test-key")
    monkeypatch.delenv("SUMMARY_AI_API_KEY", raising=False)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["prompt"] = json.loads(request.content)["messages"][1]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "En una frase\nTodo bien."}}]})

    mock_gateway(monkeypatch, handler)
    client = organizer_client()
    create_event(client, "Taller", "2026-11-18", event_type="workshop")
    create_event(client, "Friday de octubre", "2026-10-09", event_type="friday")

    assert client.post("/clients/summary", json={"month": "2026-11"}).status_code == 200
    assert "Octubre 2026" in seen["prompt"] and "Septiembre 2026" in seen["prompt"]
    assert '"sin_eventos": true' in seen["prompt"]


def test_local_database_without_key_returns_a_demo_summary_with_the_four_sections(monkeypatch):
    monkeypatch.delenv("SUMMARY_AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    report = build_report(
        date(2026, 11, 1),
        [event("Taller", "2026-11-04", "workshop"), event("Posible", "2026-11-25", "workshop", tentative=True)],
        today=date(2026, 11, 12),
    )

    text = calendar_summary.generate_summary(report)

    assert text.startswith("En una frase\nModo demostración, sin IA")
    for title in calendar_summary.SECTION_TITLES:
        assert title in text
    assert "1 evento confirmado" in text and "1 sesión tentativa por confirmar" in text
    assert "Octubre 2026: sin eventos." in text
