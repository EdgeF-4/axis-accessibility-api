"""Apply the schema and seed optional local walkthrough data."""

from __future__ import annotations

import asyncio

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


def main() -> None:
    """Run the one-shot database bootstrap."""
    apply_migrations()
    asyncio.run(seed_runtime())
    asyncio.run(dispose_engine())
    print("database schema and optional walkthrough data are ready")


if __name__ == "__main__":
    main()
