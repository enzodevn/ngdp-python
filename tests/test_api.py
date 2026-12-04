"""HTTP contract tests for the NGDP V3 API foundation."""

from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from src import __version__
from src.api.app import app
from src.api.auth import API_TOKEN_ENV_VAR
from src.data_access import DATA_BACKEND_ENV_VAR

client = TestClient(app)
TEST_API_TOKEN = "ngdp-test-token-with-at-least-32-characters"


def test_health_endpoint_exposes_versioned_service_contract() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ngdp-api",
        "service_version": __version__,
        "api_version": "v1",
    }


def test_liveness_endpoint_exposes_the_process_contract() -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ngdp-api",
        "service_version": __version__,
        "api_version": "v1",
    }


def test_readiness_endpoint_validates_the_active_backend(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.delenv(DATA_BACKEND_ENV_VAR, raising=False)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "ngdp-api",
        "service_version": __version__,
        "api_version": "v1",
        "backend": "csv",
    }


def test_readiness_endpoint_fails_closed_for_an_invalid_backend(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv(DATA_BACKEND_ENV_VAR, "unsupported")

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "The configured analytical backend is not ready."
    }


def test_api_responses_include_an_internal_request_identifier() -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    request_id = response.headers["x-request-id"]
    assert UUID(request_id).hex == request_id


def test_openapi_metadata_uses_the_product_version() -> None:
    assert app.version == __version__


def test_health_endpoint_remains_public_when_authentication_is_unset(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.delenv(API_TOKEN_ENV_VAR, raising=False)

    response = client.get("/health")

    assert response.status_code == 200


def test_energy_summary_fails_closed_when_authentication_is_unset(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.delenv(API_TOKEN_ENV_VAR, raising=False)

    response = client.get("/api/v1/energy/summary")

    assert response.status_code == 503
    assert response.json() == {"detail": "API authentication is not configured."}


def test_energy_summary_rejects_missing_bearer_token(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv(API_TOKEN_ENV_VAR, TEST_API_TOKEN)

    response = client.get("/api/v1/energy/summary")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_energy_summary_rejects_invalid_bearer_token(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv(API_TOKEN_ENV_VAR, TEST_API_TOKEN)

    response = client.get(
        "/api/v1/energy/summary",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_authenticated_energy_summary_uses_the_validated_csv_snapshot(
    monkeypatch: MonkeyPatch,
    snapshot_expected,
) -> None:
    monkeypatch.setenv(API_TOKEN_ENV_VAR, TEST_API_TOKEN)
    monkeypatch.setenv(DATA_BACKEND_ENV_VAR, "csv")

    response = client.get(
        "/api/v1/energy/summary",
        headers={"Authorization": f"Bearer {TEST_API_TOKEN}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "backend": "csv",
        "record_count": snapshot_expected.record_count,
        "source_count": len(snapshot_expected.sources),
        "month_count": len(snapshot_expected.months),
        "period_start": snapshot_expected.period_start,
        "period_end": snapshot_expected.period_end,
        "total_mwh": float(snapshot_expected.total_mwh),
        "latest_month_mwh": float(snapshot_expected.latest_month_mwh),
    }


def test_openapi_schema_documents_the_versioned_summary() -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert "/health/live" in schema["paths"]
    assert "/health/ready" in schema["paths"]
    assert "/api/v1/energy/summary" in schema["paths"]
    security_schemes = schema["components"]["securitySchemes"]
    assert any(
        definition.get("type") == "http" and definition.get("scheme") == "bearer"
        for definition in security_schemes.values()
    )
    assert schema["paths"]["/api/v1/energy/summary"]["get"]["security"]
