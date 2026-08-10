"""The public HTTP boundary always gives a safe next action."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from axis.api.errors import install_error_handlers


class _SecretInput(BaseModel):
    password: str = Field(min_length=12)


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/conflict")
    async def conflict() -> None:
        raise HTTPException(status_code=409, detail="idempotency key reused with different input")

    @app.post("/validate")
    async def validate(body: _SecretInput) -> dict[str, bool]:
        _ = body
        return {"ok": True}

    @app.get("/explode")
    async def explode() -> None:
        raise RuntimeError("database password leaked in internal exception")

    return app


@pytest.mark.asyncio
async def test_http_exception_includes_next_action() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as client:
        response = await client.get("/conflict")
    assert response.status_code == 409
    assert "Next:" in response.json()["detail"]
    assert "Idempotency-Key" in response.json()["detail"]


@pytest.mark.asyncio
async def test_validation_error_does_not_echo_input() -> None:
    submitted = "qz7"
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as client:
        response = await client.post("/validate", json={"password": submitted})
    assert response.status_code == 422
    assert "Next:" in response.json()["detail"]
    assert submitted not in response.text
    assert response.json()["errors"][0]["location"] == ["body", "password"]


@pytest.mark.asyncio
async def test_framework_404_includes_next_action() -> None:
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as client:
        response = await client.get("/missing")
    assert response.status_code == 404
    assert "Next:" in response.json()["detail"]


@pytest.mark.asyncio
async def test_unexpected_error_hides_exception_and_includes_next_action() -> None:
    transport = ASGITransport(app=_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/explode", headers={"X-Request-ID": "request-test-1"})
    assert response.status_code == 500
    assert "Next:" in response.json()["detail"]
    assert "database password" not in response.text
