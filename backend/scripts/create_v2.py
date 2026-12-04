from dotenv import load_dotenv
load_dotenv()
from app.database.database import Base, engine
import app.database.models      # existing tables
import app.database.models_v2   # new tables
Base.metadata.create_all(bind=engine)
print("v2 tables ready")
