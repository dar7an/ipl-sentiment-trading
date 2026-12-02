from __future__ import annotations

from fastapi.testclient import TestClient

from ipl_sentiment_trading.ui.server import app


def test_keyless_explicit_jev_returns_actionable_client_error():
    response = TestClient(app).get("/api/analyze", params={"match": 74, "sentiment": "jev"})
    assert response.status_code == 400
    assert "requires TYPESAFE_API_KEY or JEV_API_KEY" in response.json()["error"]
