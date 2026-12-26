from __future__ import annotations

import asyncio
from pathlib import Path

from alembic.config import Config
from sqlalchemy import select

from alembic import command
from app.core.config import settings
from app.core.security import hash_password
from app.core.utils import utcnow
from app.db.models import AdminAccount
from app.db.session import AsyncSessionLocal


def _alembic_config() -> Config:
    base = Path(__file__).resolve().parents[2]
    cfg = Config(str(base / "alembic.ini"))
    cfg.set_main_option("script_location", str(base / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    return cfg


def run_migrations() -> None:
    command.upgrade(_alembic_config(), "head")


async def seed_admin() -> None:
    async with AsyncSessionLocal() as session:
        existing = (await session.execute(select(AdminAccount).limit(1))).scalar_one_or_none()
        if existing is None:
            session.add(
                AdminAccount(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_initial_password),
                    created_at=utcnow(),
                )
            )
            await session.commit()


async def init_db() -> None:
    Path(settings.upload_dir).resolve().mkdir(parents=True, exist_ok=True)
    Path(settings.report_dir).resolve().mkdir(parents=True, exist_ok=True)
    run_migrations()
    await seed_admin()


def main() -> None:
    asyncio.run(init_db())


if __name__ == "__main__":
    main()
