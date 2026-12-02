from __future__ import annotations

from fastapi.testclient import TestClient

from ipl_sentiment_trading.ui.server import app


def test_keyless_explicit_jev_returns_actionable_client_error():
    response = TestClient(app).get("/api/analyze", params={"match": 74, "sentiment": "jev"})
    assert response.status_code == 400
    assert "requires TYPESAFE_API_KEY or JEV_API_KEY" in response.json()["error"]


def test_data_quality_endpoint_exposes_quarantine_and_limitations():
    response = TestClient(app).get("/api/data-quality", params={"match": 68})
    assert response.status_code == 200
    payload = response.json()
    assert payload["match_id"] == 68
    assert payload["comments_outside_interval_window"] == 27089
    assert "comments-outside-interval-window" in payload["issues"]
    assert "retrospective-comment-upvotes" in payload["limitations"]
    assert payload["odds_provenance"]["boundary_quotes_unverified"] > 0


def test_analyze_response_includes_data_quality_and_execution_diagnostics():
    response = TestClient(app).get(
        "/api/analyze",
        params={"match": 74, "sentiment": "none", "execution": "conservative"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["_data_quality"]["match_id"] == 74
    assert payload["formula_notes"]["execution"].startswith("conservative simulated execution")
    assert all("execution" in row["live_features"] for row in payload["intervals"])
    assert payload["intervals"][0]["live_features"]["execution"]["status"] == "not_proposed"
