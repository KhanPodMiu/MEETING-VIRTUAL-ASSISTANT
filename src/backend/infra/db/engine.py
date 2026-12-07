from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .models import Base


def create_session_factory(database_url: str, echo: bool = False) -> sessionmaker:
    engine = create_engine(database_url, echo=echo, pool_pre_ping=True)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_tables(session_factory: sessionmaker) -> None:
    Base.metadata.create_all(session_factory.kw["bind"])
