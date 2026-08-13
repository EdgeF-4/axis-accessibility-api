"""Database bootstrap failures must leave an operator recovery action."""

import pytest

from axis import bootstrap


def test_migration_failure_is_actionable_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def dispose() -> None:
        return None

    monkeypatch.setattr(
        bootstrap,
        "apply_migrations",
        lambda: (_ for _ in ()).throw(RuntimeError("database refused connection")),
    )
    monkeypatch.setattr(bootstrap, "dispose_engine", dispose)

    assert bootstrap.main() == 1
    output = capsys.readouterr().err
    assert "database bootstrap failed" in output
    assert "Next:" in output
    assert "python -m axis.bootstrap" in output
    assert "Traceback" not in output


def test_cleanup_failure_is_actionable(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def seed() -> None:
        return None

    async def fail_dispose() -> None:
        raise RuntimeError("cleanup refused")

    monkeypatch.setattr(bootstrap, "apply_migrations", lambda: None)
    monkeypatch.setattr(bootstrap, "seed_runtime", seed)
    monkeypatch.setattr(bootstrap, "dispose_engine", fail_dispose)

    assert bootstrap.main() == 1
    output = capsys.readouterr().err
    assert "cleanup failed" in output
    assert "Next:" in output
