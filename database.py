from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# 1. ກໍານົດບ່ອນເກັບໄຟລ໌ Database (SQLite)
SQLALCHEMY_DATABASE_URL = "sqlite:///./moe_system.db"

# 2. ສ້າງ Engine (ໂຕນີ້ແຫຼະທີ່ມັນຟ້ອງວ່າຫາບໍ່ເຫັນ)
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

# 3. ຕັ້ງຄ່າ Session ສໍາລັບຮັບ-ສົ່ງຂໍ້ມູນ
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 4. ສ້າງ Base Class ສໍາລັບ Models
Base = declarative_base()

# 5. Dependency ສໍາລັບດຶງ Database ໄປໃຊ້ໃນ API
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()