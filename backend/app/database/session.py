from contextlib import contextmanager
from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import get_settings


def make_engine(url: str):
    if not url.startswith("postgresql"):
        raise ValueError("PostgreSQL/PostGIS is required.")
    return create_engine(
        url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args={"connect_timeout": 5}
    )


def get_engine():
    return make_engine(get_settings().database_url.get_secret_value())


class Database:
    def __init__(self, engine):
        self.engine = engine
        self.session_factory = sessionmaker(engine, expire_on_commit=False)

    @contextmanager
    def transaction(self):
        with self.session_factory() as session:
            with session.begin():
                yield session


def get_db(request: Request):
    with request.app.state.database.session_factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
