from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


# psycopg 3 is used by this project. Accept a standard Supabase URI as well.
database_url = settings.database_url.replace(
    "postgresql://", "postgresql+psycopg://", 1
) if settings.database_url.startswith("postgresql://") else settings.database_url

engine = create_engine(database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
