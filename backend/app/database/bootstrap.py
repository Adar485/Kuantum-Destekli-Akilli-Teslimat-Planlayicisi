from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from app.config import get_settings
from .session import make_engine


def migrate(settings=None):
    settings = settings or get_settings()
    engine = make_engine((settings.migration_database_url or settings.database_url).get_secret_value())
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT pg_advisory_lock(771277003)"))
            connection.commit()
            try:
                root = Path(__file__).resolve().parents[2]
                config = Config(str(root / "alembic.ini"))
                config.set_main_option("script_location", str(root / "app/database/migrations"))
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                connection.commit()
            finally:
                connection.rollback()
                connection.execute(text("SELECT pg_advisory_unlock(771277003)"))
                connection.commit()
    finally:
        engine.dispose()
