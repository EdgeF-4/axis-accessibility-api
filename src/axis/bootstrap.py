"""Apply the schema and seed optional local walkthrough data."""

from __future__ import annotations

import asyncio
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from axis.auth.passwords import hash_password
from axis.config import get_settings
from axis.db.base import dispose_engine, session_scope
from axis.db.models import Role, RoleAssignment, User
from axis.db.seed import seed_taxonomy
from axis.db.seed_iam import seed_iam
from axis.ids import new_id


def apply_migrations() -> None:
    """Upgrade the configured database to the bundled schema head."""
    command.upgrade(Config("alembic.ini"), "head")


async def seed_runtime() -> None:
    """Seed catalogs and an environment-configured walkthrough user."""
    settings = get_settings()
    email = settings.demo_user_email.strip()
    supplied_secret = settings.demo_user_password.get_secret_value()
    if bool(email) != bool(supplied_secret):
        raise RuntimeError(
            "walkthrough identity settings must be configured together. "
            "Next: set both AXIS_DEMO_USER_EMAIL and AXIS_DEMO_USER_PASSWORD, or unset both."
        )

    async with session_scope() as session:
        await seed_iam(session)
        await seed_taxonomy(session)
        if not email:
            return
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                id=new_id(),
                email=email,
                password_hash=hash_password(supplied_secret),
                full_name="Local walkthrough editor",
                is_active=True,
            )
            session.add(user)
            await session.flush()
        editor = (await session.execute(select(Role).where(Role.name == "editor"))).scalar_one()
        assignment = await session.get(RoleAssignment, (user.id, editor.id))
        if assignment is None:
            session.add(RoleAssignment(user_id=user.id, role_id=editor.id))


def main() -> int:
    """Run the one-shot database bootstrap."""
    try:
        apply_migrations()
        asyncio.run(seed_runtime())
    except Exception as exc:
        detail = str(exc).strip() or exc.__class__.__name__
        if "next:" not in detail.lower():
            detail = (
                f"{detail}. Next: verify AXIS_DB_DSN, start Postgres, inspect the migrate "
                "service log, and rerun python -m axis.bootstrap."
            )
        print(f"database bootstrap failed: {detail}", file=sys.stderr)
        return 1
    finally:
        try:
            asyncio.run(dispose_engine())
        except Exception as exc:
            print(
                "database bootstrap cleanup failed: "
                f"{exc.__class__.__name__}. Next: stop the bootstrap process, verify the "
                "database is reachable, and rerun python -m axis.bootstrap.",
                file=sys.stderr,
            )
            return 1
    print("database schema and optional walkthrough data are ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
