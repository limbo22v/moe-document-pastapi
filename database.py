from sqlalchemy import create_engine, inspect, text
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

def ensure_schema():
    inspector = inspect(engine)
    if "schools" not in inspector.get_table_names():
        return

    school_columns = {column["name"] for column in inspector.get_columns("schools")}
    if "code" not in school_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE schools ADD COLUMN code VARCHAR"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_schools_code ON schools (code)"))

    if "level_type" not in school_columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE schools ADD COLUMN level_type VARCHAR DEFAULT 'ມັດທະຍົມ'")
            )

# 5. Dependency ສໍາລັບດຶງ Database ໄປໃຊ້ໃນ API
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
