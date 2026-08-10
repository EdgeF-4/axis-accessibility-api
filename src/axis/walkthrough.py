"""Standard-library client that proves the live reference contract end to end."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, cast
from uuid import uuid4


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is missing. Next: export it exactly as shown in README.md.")
    return value


def _request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, object] | None = None,
    form: dict[str, str] | None = None,
    token: str | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    body: bytes | None = None
    request_headers = dict(headers or {})
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    elif form is not None:
        body = urllib.parse.urlencode(form).encode("utf-8")
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    url = f"{base_url.rstrip('/')}{path}"
    if urllib.parse.urlparse(url).scheme not in {"http", "https"}:
        raise RuntimeError("AXIS_URL must use http or https. Next: correct AXIS_URL and retry.")
    request = urllib.request.Request(  # noqa: S310 -- URL scheme is restricted above
        url,
        data=body,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return cast("dict[str, Any]", json.loads(response.read()))
    except urllib.error.HTTPError as exc:
        public_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"{method} {path} returned HTTP {exc.code}: {public_body}. "
            "Next: follow the response detail, then rerun this command."
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"cannot reach {base_url}. Next: run docker compose ps and check /api/v1/readyz."
        ) from exc


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(f"{message}. Next: inspect docker compose logs api worker.")


def run() -> str:
    """Exercise readiness, auth, durable work, persisted facts, and ranking."""
    started = time.monotonic()
    base_url = os.getenv("AXIS_URL", "http://127.0.0.1:18000")
    email = _required_env("AXIS_DEMO_USER_EMAIL")
    password = _required_env("AXIS_DEMO_USER_PASSWORD")

    ready = _request(base_url, "/api/v1/readyz")
    _assert(ready.get("status") == "ok", "readiness did not report ok")

    tokens = _request(
        base_url,
        "/api/v1/auth/token",
        method="POST",
        form={"username": email, "password": password},
    )
    token = str(tokens["access_token"])
    run_id = uuid4().hex
    venue = _request(
        base_url,
        "/api/v1/venues",
        method="POST",
        token=token,
        payload={
            "name": f"Contract Hotel {run_id[:8]}",
            "venue_type": "hotel",
            "country_code": "DE",
            "description": "Local contract walkthrough venue",
        },
    )
    venue_id = str(venue["id"])
    accepted = _request(
        base_url,
        f"/api/v1/venues/{venue_id}/ingest",
        method="POST",
        token=token,
        headers={"Idempotency-Key": f"walkthrough-{run_id}"},
        payload={
            "text": (
                "Step-free entrance from the street; bathroom has a roll-in shower "
                "with a fold-down seat."
            )
        },
    )
    job_id = str(accepted["job_id"])
    job: dict[str, Any] = {"status": "queued"}
    for _ in range(30):
        job = _request(base_url, f"/api/v1/jobs/{job_id}", token=token)
        if job.get("status") in {"succeeded", "failed", "dlq"}:
            break
        time.sleep(1)
    _assert(job.get("status") == "succeeded", f"job ended as {job.get('status')}")

    detail = _request(base_url, f"/api/v1/venues/{venue_id}", token=token)
    keys = {str(item["attribute_key"]) for item in detail.get("datapoints", [])}
    expected = {"step_free_entrance", "roll_in_shower", "shower_seat"}
    _assert(expected <= keys, f"expected facts missing: {sorted(expected - keys)}")
    query = urllib.parse.quote("roll-in shower step-free")
    search = _request(base_url, f"/api/v1/venues/search/semantic?q={query}", token=token)
    ranked_ids = {str(item["venue_id"]) for item in search.get("items", [])}
    _assert(venue_id in ranked_ids, "created venue was not returned by lexical ranking")

    elapsed = time.monotonic() - started
    return (
        f"ready=ok job=succeeded facts={len(keys)} expected_facts=present "
        f"ranked=yes elapsed_seconds={elapsed:.1f}"
    )


def main() -> None:
    """CLI entry point."""
    try:
        print(run())
    except (KeyError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
