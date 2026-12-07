from fastapi.testclient import TestClient

from app.rules import analyse_request, collect_questions
from app.schemas import ProjectType, Status

from app.main import _append_ai_items, app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["storage"] == "none"


def test_analyze_endpoint_returns_evidence_items():
    response = client.post(
        "/api/analyze",
        json={"text": "Build a modern website quickly.", "project_type": "auto"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["project_type"] == "website"
    assert payload["items"]
    assert payload["quote_gate"]
    assert "Website" in [item["label"] for item in payload["items"]]


def test_analyze_rejects_blank_input():
    response = client.post("/api/analyze", json={"text": "  ", "project_type": "auto"})
    assert response.status_code == 422


def test_reply_endpoint_accepts_current_items():
    initial = client.post(
        "/api/analyze",
        json={"text": "Build a website quickly.", "project_type": "auto"},
    ).json()
    response = client.post(
        "/api/reply",
        json={
            "original_text": initial["original_text"],
            "project_type": initial["project_type"],
            "items": initial["items"],
            "reply_text": "Launch on 20 December.",
        },
    )
    assert response.status_code == 200
    assert response.json()["matched_count"] >= 1


def test_ai_proposals_are_quote_gated_and_never_auto_confirmed():
    text = "Build an online store. I do not want a payment gateway. Add order tracking."
    project_type, items, _ = analyse_request(text, ProjectType.website)
    merged = _append_ai_items(
        text,
        items,
        [
            {
                "category": "feature",
                "key": "order_tracking",
                "label": "Order tracking",
                "quote": "order tracking",
                "polarity": "required",
            },
            {
                "category": "feature",
                "key": "invented_feature",
                "label": "Admin console",
                "quote": "admin console",
                "polarity": "required",
            },
        ],
    )

    proposed = next(item for item in merged if item.key == "order_tracking")
    assert proposed.status == Status.unclear
    assert proposed.quote == "order tracking"
    assert any(flag.type == "ai_review" for flag in proposed.flags)
    assert not any(item.key == "invented_feature" for item in merged)

    gateway = next(item for item in merged if item.label == "Payment gateway")
    assert sum(flag.type == "negation" for flag in gateway.flags) == 1
    question_keys = [question.key for question in collect_questions(merged)]
    assert len(question_keys) == len(set(question_keys))
