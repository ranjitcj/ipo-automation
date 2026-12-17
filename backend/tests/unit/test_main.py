
from fastapi.testclient import TestClient

import app.main as main


def test_1_8_T1_database_up_returns_ready_200(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        main,
        "check_database_connection",
        lambda: True,
    )

    monkeypatch.setattr(
        main.settings,
        "storage_root",
        tmp_path,
    )

    client = TestClient(main.app)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "ready"
    assert body["checks"]["db"] is True
    assert body["checks"]["storage"] is True


def test_1_8_T2_database_down_returns_503(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        main,
        "check_database_connection",
        lambda: False,
    )

    monkeypatch.setattr(
        main.settings,
        "storage_root",
        tmp_path,
    )

    client = TestClient(main.app)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503

    body = response.json()

    assert body["status"] == "not_ready"
    assert body["checks"]["db"] is False


def test_1_8_T3_request_id_header(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        main.settings,
        "storage_root",
        tmp_path,
    )

    client = TestClient(main.app)

    response = client.get(
        "/api/v1/health/live",
        headers={
            "X-Request-ID": "test-request-123",
        },
    )

    assert response.status_code == 200

    assert (
        response.headers["X-Request-ID"]
        == "test-request-123"
    )


def test_1_8_T4_live_endpoint_works_when_database_down(
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "check_database_connection",
        lambda: False,
    )

    client = TestClient(main.app)

    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_1_8_T5_storage_unavailable_returns_503(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        main,
        "check_database_connection",
        lambda: True,
    )

    missing_storage = tmp_path / "missing"

    monkeypatch.setattr(
        main.settings,
        "storage_root",
        missing_storage,
    )

    client = TestClient(main.app)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["storage"] is False


def test_r1_health_endpoint_db_up_returns_200(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "check_database_connection", lambda: True)
    monkeypatch.setattr(main.settings, "storage_root", tmp_path)

    client = TestClient(main.app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["db"] is True
    assert body["checks"]["storage"] is True


def test_r1_health_endpoint_db_down_returns_503_naming_check(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "check_database_connection", lambda: False)
    monkeypatch.setattr(main.settings, "storage_root", tmp_path)

    client = TestClient(main.app)
    response = client.get("/api/v1/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["db"] is False
    assert body["checks"]["storage"] is True


def test_r1_frontend_app_calls_api_v1_health():
    from pathlib import Path

    app_jsx = (
        Path(__file__).resolve().parents[3]
        / "frontend"
        / "src"
        / "App.jsx"
    )
    assert "/api/v1/health" in app_jsx.read_text(encoding="utf-8")


def test_r2_all_app_modules_and_document_libraries_importable():
    import importlib
    import pkgutil
    import app

    for mod in pkgutil.walk_packages(app.__path__, prefix="app."):
        importlib.import_module(mod.name)

    for third_party in ("yaml", "pymupdf", "pdfplumber", "openpyxl", "docx", "pptx"):
        importlib.import_module(third_party)
