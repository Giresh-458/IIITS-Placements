"""Create the SQLAlchemy schema for the SQLite verification database."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.storage.database import DatabaseManager
from src.storage.models.alerts import SystemAlert  # noqa: F401 - registers table
from src.storage.models.outreach import Base


async def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url or not url.startswith("sqlite"):
        raise SystemExit("DATABASE_URL must be a SQLite URL for this helper")
    manager = DatabaseManager(url)
    await manager.connect()
    async with manager.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await manager.disconnect()
    print("sqlite schema ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
