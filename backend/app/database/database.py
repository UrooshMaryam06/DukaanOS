import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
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


def ensure_business_schema():
    """Add fields introduced after the initial demo database was created."""
    additions = {
        "orders": {
            "fulfilled_amount": "FLOAT",
            "source_image": "TEXT",
            "source_filename": "VARCHAR",
        },
        "order_items": {
            "fulfilled_quantity": "INTEGER",
        },
    }
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in additions.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))

