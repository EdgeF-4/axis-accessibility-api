"""Regression checks for the executable local Compose contract."""

from pathlib import Path


def test_worker_healthcheck_allows_the_measured_cold_host_budget() -> None:
    """ARQ health checks need more than three seconds on a constrained host."""
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    worker = compose.split("\n  worker:\n", maxsplit=1)[1].split("\n  db:\n", maxsplit=1)[0]

    assert 'test: ["CMD", "arq", "--check", "axis.ingestion.tasks.WorkerSettings"]' in worker
    assert "timeout: 10s" in worker
