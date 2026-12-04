import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE = f"sqlite:///{BASE_DIR / 'dukaanos.db'}".replace("\\", "/")

raw_url = os.getenv("DATABASE_URL")
engine = None

if raw_url and raw_url.startswith("postgresql"):
    try:
        test_engine = create_engine(raw_url, connect_args={"connect_timeout": 1})
        with test_engine.connect():
            pass
        engine = test_engine
    except Exception as e:
        pass

if engine is None:
    engine = create_engine(DEFAULT_SQLITE, connect_args={"check_same_thread": False, "timeout": 15})

SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

