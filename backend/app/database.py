from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.core.config import settings


def create_database(url):
    sqlite = url.startswith("sqlite:")
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15} if sqlite else {})
    if sqlite:
        @event.listens_for(engine, "connect")
        def enable_integrity(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine


engine = create_database(settings.database_url)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def db_session():
    with SessionLocal() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
