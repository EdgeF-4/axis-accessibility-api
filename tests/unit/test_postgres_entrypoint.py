"""The bundled database entrypoint wraps tool failures with recovery."""

import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_missing_pgdata_names_next_action() -> None:
    env = os.environ.copy()
    env.pop("PGDATA", None)
    result = subprocess.run(
        ["/bin/sh", "docker/postgres-entrypoint.sh", "postgres"],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "PGDATA is required" in result.stderr
    assert "Next:" in result.stderr


def test_initdb_failure_names_next_action(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    initdb = fake_bin / "initdb"
    initdb.write_text(
        "#!/bin/sh\nprintf '%s\\n' 'raw initdb failure' >&2\nexit 7\n",
        encoding="utf-8",
    )
    initdb.chmod(initdb.stat().st_mode | stat.S_IXUSR)
    data = tmp_path / "data"

    result = subprocess.run(
        ["/bin/sh", "docker/postgres-entrypoint.sh", "postgres"],
        cwd=ROOT,
        env={
            **os.environ,
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "PGDATA": str(data),
            "POSTGRES_PASSWORD": "local-test-password",
        },
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 1
    assert "initdb did not initialize PGDATA" in result.stderr
    assert "raw initdb failure" in result.stderr
    assert "Next:" in result.stderr
