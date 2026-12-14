
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.exceptions import (
    NotFound,
    register_exception_handlers,
)


def create_test_app():

    app = FastAPI()

    register_exception_handlers(app)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request.state.request_id = "test-request-123"

        response = await call_next(request)

        response.headers["X-Request-ID"] = "test-request-123"

        return response

    @app.get("/not-found")
    def not_found():
        raise NotFound(
            message="IPO case not found"
        )

    @app.get("/unexpected")
    def unexpected():
        raise ValueError("Sensitive internal error")

    @app.get("/details")
    def details():
        raise NotFound(
            message="Case not found",
            details={
                "case_id": "CASE-001",
                "resource": "ipo_case",
            },
        )

    return app


def test_1_5_T1_not_found_returns_404():
    client = TestClient(
        create_test_app(),
        raise_server_exceptions=False,
    )

    response = client.get("/not-found")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
    assert response.json()["message"] == "IPO case not found"


def test_1_5_T2_unexpected_exception_returns_500():
    client = TestClient(
        create_test_app(),
        raise_server_exceptions=False,
    )

    response = client.get("/unexpected")

    assert response.status_code == 500

    body = response.json()

    assert body["code"] == "INTERNAL_SERVER_ERROR"
    assert body["request_id"] == "test-request-123"

    assert "Sensitive internal error" not in response.text
    assert "Traceback" not in response.text


def test_1_5_T3_details_serialised():
    client = TestClient(
        create_test_app(),
        raise_server_exceptions=False,
    )

    response = client.get("/details")

    assert response.status_code == 404

    body = response.json()

    assert body["details"]["case_id"] == "CASE-001"
    assert body["details"]["resource"] == "ipo_case"
