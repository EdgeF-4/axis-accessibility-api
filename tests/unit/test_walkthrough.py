"""Fast local tests for the standard-library live proof client."""

from __future__ import annotations

from typing import Any

import pytest

import axis.walkthrough as walkthrough


def test_walkthrough_runs_complete_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AXIS_URL", "http://127.0.0.1:18000")
    monkeypatch.setenv("AXIS_DEMO_USER_EMAIL", "walkthrough@example.com")
    monkeypatch.setenv("AXIS_DEMO_USER_PASSWORD", "local-test-value")
    monkeypatch.setattr("axis.walkthrough.time.sleep", lambda _seconds: None)

    def fake_request(
        _base_url: str,
        path: str,
        **_kwargs: object,
    ) -> dict[str, Any]:
        if path == "/api/v1/readyz":
            return {"status": "ok"}
        if path == "/api/v1/auth/token":
            return {"access_token": "local-token"}
        if path == "/api/v1/venues":
            return {"id": "venue-1"}
        if path == "/api/v1/venues/venue-1/ingest":
            return {"job_id": "job-1"}
        if path == "/api/v1/jobs/job-1":
            return {"status": "succeeded"}
        if path == "/api/v1/venues/venue-1":
            return {
                "datapoints": [
                    {"attribute_key": "step_free_entrance"},
                    {"attribute_key": "roll_in_shower"},
                    {"attribute_key": "shower_seat"},
                ]
            }
        if path.startswith("/api/v1/venues/search/semantic"):
            return {"items": [{"venue_id": "venue-1"}]}
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(walkthrough, "_request", fake_request)
    result = walkthrough.run()
    assert "ready=ok" in result
    assert "expected_facts=present" in result
    assert "ranked=yes" in result


def test_walkthrough_missing_environment_is_actionable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AXIS_DEMO_USER_EMAIL", raising=False)
    with pytest.raises(RuntimeError, match="Next: export"):
        walkthrough._required_env("AXIS_DEMO_USER_EMAIL")


def test_walkthrough_rejects_non_http_url() -> None:
    with pytest.raises(RuntimeError, match="must use http or https"):
        walkthrough._request("file:///tmp/axis", "/api/v1/readyz")


def test_walkthrough_assertion_is_actionable() -> None:
    with pytest.raises(RuntimeError, match="Next: inspect"):
        walkthrough._assert(False, "contract failed")
