import pytest
from sqlalchemy import text

from src.storage.database import DatabaseManager
from src.storage.models.outreach import Base


@pytest.mark.asyncio
async def test_connect_is_idempotent_and_keeps_in_memory_schema():
    manager = DatabaseManager("sqlite:///:memory:")
    await manager.connect()
    async with manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await manager.connect()

    async with manager.engine.connect() as conn:
        result = await conn.execute(text("SELECT count(*) FROM outreach_leads"))
        assert result.scalar() == 0

    await manager.disconnect()
    assert manager.engine is None
