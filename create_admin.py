import os
from database import SessionLocal, engine, Base
import models, auth

def rebuild_database():
    # 1. ລຶບໄຟລ໌ Database ເກົ່າຖິ້ມ (ຖ້າມີ)
    db_file = "moe_system.db"
    if os.path.exists(db_file):
        os.remove(db_file)
        print(f"🗑️ ລຶບ Database ເກົ່າ ({db_file}) ແລ້ວ!")

    # 2. ສ້າງ Tables ທັງໝົດໃໝ່ຕາມ models.py
    Base.metadata.create_all(bind=engine)
    print("🏗️ ສ້າງໂຄງສ້າງ Database ໃໝ່ສົມບູນ!")

    db = SessionLocal()

    # 3. ເພີ່ມ User ຕົວຢ່າງແຍກຕາມສິດ
    users_to_create = [
        {"username": "admin", "pwd": "123", "level": "admin", "dist": None, "prov": None},
        {"username": "district_user", "pwd": "123", "level": "district", "dist": "ຈັນທະບູລີ", "prov": "ນະຄອນຫຼວງວຽງຈັນ"},
        {"username": "province_user", "pwd": "123", "level": "province", "dist": None, "prov": "ນະຄອນຫຼວງວຽງຈັນ"},
    ]

    for u in users_to_create:
        new_user = models.User(
            username=u["username"],
            hashed_password=auth.get_password_hash(u["pwd"]),
            level=u["level"],
            district=u["dist"],
            province=u["prov"]
        )
        db.add(new_user)

    # 4. ເພີ່ມໂຮງຮຽນຕົວຢ່າງ
    sample_school = models.School(code="SAMPLE-001", name="ມສ ວຽງຈັນ", district="ຈັນທະບູລີ", province="ນະຄອນຫຼວງວຽງຈັນ")
    db.add(sample_school)

    db.commit()
    db.close()
    print("✅ ເພີ່ມຂໍ້ມູນ Admin ແລະ ໂຮງຮຽນຕົວຢ່າງສຳເລັດ!")

if __name__ == "__main__":
    rebuild_database()
