import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

workspace = TemporaryDirectory(prefix="ayurgenix-tests-")
root = Path(workspace.name).resolve()
os.environ["AYUR_DATABASE_URL"] = "sqlite:///" + (root / "test.sqlite3").as_posix()
os.environ["AYUR_STORAGE"] = str(root / "private")
os.environ["AYUR_SMTP_HOST"] = ""

from alembic import command
from alembic.config import Config
from app.database import engine


@pytest.fixture(scope="session", autouse=True)
def schema():
    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()
    workspace.cleanup()
