import os
import shutil
from pathlib import Path

import pytest

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///file:memdb1?mode=memory&cache=shared&uri=true"


@pytest.fixture(scope="session", autouse=True)
def preserve_runtime_artifacts(tmp_path_factory):
    """Keep the live evidence in artifacts/ intact after the test session.

    Some pipeline tests write to artifacts/ directly. Snapshot the directory
    before they run and restore it afterwards so a test run cannot destroy the
    evidence from the last live certification run.
    """
    project_root = Path(__file__).resolve().parent
    artifacts = project_root / "artifacts"
    if not artifacts.is_dir():
        yield
        return

    backup_root = tmp_path_factory.mktemp("artifacts_backup")
    shutil.copytree(artifacts, backup_root / "artifacts")
    try:
        yield
    finally:
        if artifacts.exists():
            shutil.rmtree(artifacts)
        shutil.copytree(backup_root / "artifacts", artifacts)
