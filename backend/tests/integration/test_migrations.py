from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.db.models import ALL_MODELS


def test_alembic_upgrade_creates_all_tables(tmp_path):
    db_file = tmp_path / "migration_test.db"
    base = Path(__file__).resolve().parents[2]
    cfg = Config(str(base / "alembic.ini"))
    cfg.set_main_option("script_location", str(base / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    expected = {model.__tablename__ for model in ALL_MODELS}
    assert expected.issubset(tables), expected - tables
    assert "alembic_version" in tables
    engine.dispose()
