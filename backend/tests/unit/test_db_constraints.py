from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.utils import utcnow
from app.db.models import ALL_MODELS, AdminAccount, Document, ModelConfig
from app.db.session import AsyncSessionLocal


def test_model_count():
    assert len(ALL_MODELS) == 22


@pytest.mark.asyncio
async def test_unique_constraints_and_checks():
    async with AsyncSessionLocal() as session:
        session.add(AdminAccount(username="admin", password_hash="x", created_at=utcnow()))
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with AsyncSessionLocal() as session:
        session.add(
            Document(
                file_name="bad.exe",
                file_type="exe",
                size_bytes=10,
                storage_path="x",
                status="parsing",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with AsyncSessionLocal() as session:
        session.add(
            Document(
                file_name="empty.md",
                file_type="md",
                size_bytes=0,
                storage_path="x",
                status="parsing",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


@pytest.mark.asyncio
async def test_partial_unique_active_model_config():
    async with AsyncSessionLocal() as session:
        session.add(
            ModelConfig(
                provider="p1",
                region="domestic",
                base_url="http://x",
                model_name="m",
                api_key_encrypted="enc",
                is_active=True,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
        session.add(
            ModelConfig(
                provider="p2",
                region="domestic",
                base_url="http://x",
                model_name="m",
                api_key_encrypted="enc",
                is_active=True,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()
