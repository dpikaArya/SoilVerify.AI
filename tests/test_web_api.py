"""Tests for the SoilVerify.AI local web interface and API.

Requires the optional web dependencies (fastapi, uvicorn, python-dotenv,
httpx) declared in requirements.txt.
"""

import pytest
from fastapi.testclient import TestClient

from web.main import app
from web.schemas import VerifyRequest, VerifyResponse

S01_READINGS = {
    "pH": 8.82, "EC": 191, "OC": 1.5825, "N": 571, "P": 80.67, "K": 416,
    "S": 10.1, "Zn": 14.199, "Fe": 10.57, "Mn": 46.16, "Cu": 6, "B": 0.138,
}


def _full_payload(sample_id="S01", **overrides):
    readings = [{"parameter": p, "value": v} for p, v in S01_READINGS.items()]
    payload = {"sample_id": sample_id, "readings": readings}
    payload.update(overrides)
    return payload


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("route", [
    "/", "/api/health", "/api/parameters", "/api/example",
    "/static/styles.css", "/static/app.js",
])
def test_seed_routes_available(client, route):
    res = client.get(route)
    assert res.status_code == 200


def test_parameters_include_12_shc_params_with_bands(client):
    data = client.get("/api/parameters").json()
    assert data["mode"] == "live"
    names = [p["parameter"] for p in data["parameters"]]
    assert names == ["pH", "EC", "OC", "N", "P", "K", "S", "Zn", "Fe", "Mn", "Cu", "B"]
    ph = next(p for p in data["parameters"] if p["parameter"] == "pH")
    assert [b["name"] for b in ph["bands"]] == ["Acidic", "Neutral", "Alkaline"]
    zn = next(p for p in data["parameters"] if p["parameter"] == "Zn")
    assert zn["deficiency_threshold"] == 0.6
    assert zn["upper_limit_configured"] is False


def test_example_returns_numeric_readings(client):
    data = client.get("/api/example").json()
    assert data["sample_id"] == "S01"
    assert len(data["readings"]) == 12
    for reading in data["readings"]:
        assert reading["value"] is not None


def test_verify_returns_generated_response(client):
    res = client.post("/api/verify", json=_full_payload())
    assert res.status_code == 200
    data = res.json()
    assert data["request_id"]
    assert data["generated_at"]
    assert data["backend"] == "soilverify_local"
    assert data["mode"] == "live"
    # Deep validator: response must satisfy the published contract.
    VerifyResponse.model_validate(data)

    verification = data["verification"]
    assert verification["sample_id"] == "S01"
    assert verification["overall_status"]["verdict"] in {
        "Verified", "Needs Review", "Not Verified"}
    assert len(verification["parameters"]) == 12
    for param in verification["parameters"]:
        assert param["verdict"] in {"Pass", "Needs Review", "Fail", "Missing"}
        assert param["parameter"] in {p["parameter"]
                                      for p in client.get("/api/parameters").json()["parameters"]}


def test_verify_s01_matches_engine_decision(client):
    # The bundled example raises a Kjeldahl/Available-N method identity
    # conflict in the real engine; the API must surface it (never fabricate).
    data = client.post("/api/verify", json=_full_payload()).json()
    status = data["verification"]["overall_status"]
    assert status["code"] == "VERIFICATION REQUIRED"
    n = next(p for p in data["verification"]["parameters"] if p["parameter"] == "N")
    assert n["verdict"] == "Fail"
    assert "method" in " ".join(n["issues"]).lower()


def test_verify_all_blank_is_incomplete(client):
    payload = {"sample_id": "S99", "readings": [
        {"parameter": p, "value": None} for p in S01_READINGS]}
    data = client.post("/api/verify", json=payload).json()
    assert data["verification"]["overall_status"]["code"] == "INCOMPLETE"
    assert data["verification"]["overall_status"]["verdict"] == "Not Verified"


def test_verify_rejects_unknown_parameter(client):
    payload = _full_payload(readings=[{"parameter": "Xx", "value": 1.0}])
    res = client.post("/api/verify", json=payload)
    assert res.status_code == 422


def test_verify_rejects_non_numeric_value(client):
    payload = _full_payload(readings=[{"parameter": "pH", "value": "abc"}])
    res = client.post("/api/verify", json=payload)
    assert res.status_code == 422


def test_verify_rejects_duplicate_parameter(client):
    payload = _full_payload(readings=[{"parameter": "pH", "value": 7.2},
                                      {"parameter": "pH", "value": 7.3}])
    res = client.post("/api/verify", json=payload)
    assert res.status_code == 422


def test_verify_rejects_non_finite_value(client):
    payload = _full_payload(readings=[{"parameter": "pH", "value": "nan"}])
    res = client.post("/api/verify", json=payload)
    assert res.status_code == 422


def test_verify_rejects_empty_readings(client):
    payload = _full_payload(readings=[])
    res = client.post("/api/verify", json=payload)
    assert res.status_code == 422


def test_verify_accepts_unit_and_method_lineage(client):
    reading = {"parameter": "N", "value": 350.0, "unit": "kg/ha",
               "method": "alkaline permanganate distillation"}
    payload = {"sample_id": "S01", "readings": [reading]}
    data = client.post("/api/verify", json=payload).json()
    n = next(p for p in data["verification"]["parameters"] if p["parameter"] == "N")
    # Declaring an available-N index method clears the Kjeldahl conflict.
    assert "method_identity_conflict" not in " ".join(n["issues"]).lower()