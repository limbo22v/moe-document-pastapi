from fastapi import FastAPI, Depends, Request, Form, File, UploadFile, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import os
import shutil
import time
from typing import List

import models, auth, database
from database import engine, get_db

# ສ້າງ Database Tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI()

# ເຊື່ອມຕໍ່ Static ແລະ Templates
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
templates = Jinja2Templates(directory="templates")

# --- Utility Functions ---
@app.get("/")
async def root():
    return RedirectResponse(url="/login-web")

# --- 1. ລະບົບຈັດການຜູ້ໃຊ້ (User Management) ---

@app.get("/users", response_class=HTMLResponse)
async def manage_users(request: Request, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        return RedirectResponse(url="/dashboard")
    users = db.query(models.User).all()
    return templates.TemplateResponse(
    request=request,
    name="users.html",
    context={"users": users, "user": current_user}
)

@app.post("/users/add")
async def add_user(
    username: str = Form(...),
    password: str = Form(...),
    level: str = Form(...),
    province: str = Form(None),
    district: str = Form(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    existing_user = db.query(models.User).filter(models.User.username == username).first()
    if existing_user:
        return RedirectResponse(url="/users?error=Username already exists", status_code=303)

    # Clean Data ຕາມ Level
    if level == "admin":
        province, district = None, None
    elif level == "province":
        district = None

    hashed_pwd = auth.get_password_hash(password)
    new_user = models.User(
        username=username,
        hashed_password=hashed_pwd,
        level=level,
        province=province,
        district=district
    )
    db.add(new_user)
    db.commit()
    return RedirectResponse(url="/users", status_code=302)

@app.post("/users/edit")
async def edit_user(
    user_id: int = Form(...),
    username: str = Form(...),
    level: str = Form(...),
    province: str = Form(None),
    district: str = Form(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user:
        user.username = username
        user.level = level
        # Clean Data ກ່ອນອັບເດດ
        user.province = province if level != "admin" else None
        user.district = district if level == "district" else None
        db.commit()
    return RedirectResponse(url="/users", status_code=302)

@app.get("/users/get/{user_id}")
async def get_user_data(user_id: int, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"id": user.id, "username": user.username, "level": user.level, "province": user.province, "district": user.district}

@app.get("/users/delete/{user_id}")
async def delete_user(user_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user and user.username != "admin":
        db.delete(user)
        db.commit()
    return RedirectResponse(url="/users", status_code=302)

# --- 2. ລະບົບຈັດການໂຮງຮຽນ (School Management) ---

@app.get("/schools", response_class=HTMLResponse)
async def manage_schools(request: Request, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        return RedirectResponse(url="/dashboard")
    schools = db.query(models.School).all()
    return templates.TemplateResponse(
    request=request,
    name="schools.html",
    context={"schools": schools, "user": current_user}
)

@app.post("/schools/add")
async def add_school(name: str = Form(...), district: str = Form(...), province: str = Form(...), db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    new_school = models.School(name=name, district=district, province=province)
    db.add(new_school)
    db.commit()
    return RedirectResponse(url="/schools", status_code=302)

# --- 3. ລະບົບເອກະສານ (Document & Dashboard) ---

@app.get("/upload")
async def upload_page(request: Request, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    # 1. ຕ້ອງ Query ເອົາຂໍ້ມູນໂຮງຮຽນມາໄວ້ໃນຕົວແປ schools ກ່ອນ
    schools = db.query(models.School).all()
    
    # 2. ຈຶ່ງຈະສາມາດສົ່ງຄ່າ context ແບບນີ້ໄດ້
    return templates.TemplateResponse(
        request=request,
        name="upload.html",
        context={"schools": schools, "user": current_user}
    )

@app.post("/upload")
async def handle_upload(
    title: str = Form(...), doc_type: str = Form(...), school_id: int = Form(...), year: str = Form(...),
    file: UploadFile = File(...), db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)
):
    upload_dir = "uploads"
    os.makedirs(upload_dir, exist_ok=True)
    
    # ປ້ອງກັນໄຟລ໌ຊື່ຊ້ຳກັນໂດຍການໃສ່ Timestamp
    filename = f"{int(time.time())}_{file.filename}"
    file_path = os.path.join(upload_dir, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    new_doc = models.Document(
        title=title, doc_type=doc_type, file_path=file_path,
        school_id=school_id, owner_id=current_user.id, year=year
    )
    db.add(new_doc)
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=302)

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request, year: str = None, doc_type: str = None, province: str = None, district: str = None,
    db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)
):
    query = db.query(models.Document).join(models.School)
    school_count_query = db.query(models.School)

    # 🔒 Hierarchical Access Control
    if current_user.level == "district":
        query = query.filter(models.School.district == current_user.district)
        school_count_query = school_count_query.filter(models.School.district == current_user.district)
    elif current_user.level == "province":
        query = query.filter(models.School.province == current_user.province)
        school_count_query = school_count_query.filter(models.School.province == current_user.province)

    # 🔍 Search Filters
    if year: query = query.filter(models.Document.year == year)
    if doc_type: query = query.filter(models.Document.doc_type == doc_type)
    if province and current_user.level == "admin": query = query.filter(models.School.province == province)
    if district and current_user.level != "district": query = query.filter(models.School.district == district)

    documents = query.order_by(models.Document.id.desc()).all()
    
    # Chart Data Logic
    chart_labels = ["ແຜນຄິດໄລ່ງົບປະມານແລະສັງລວມງົບປະມານທັງໝົດ", "ແຜນພັດທະນາໂຮງຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ", "ບົດສະຫຼຸບລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ"]
    chart_counts = [len([d for d in documents if d.doc_type == label]) for label in chart_labels]

    return templates.TemplateResponse(
    request=request,
    name="dashboard.html",
    context={
        "documents": documents,
        "chart_data": chart_counts,
        "total_docs": len(documents),
        "total_schools": school_count_query.count(),
        "user": current_user
    }
)

# --- 4. ລະບົບ Authentication ---

@app.get("/login-web", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.post("/login-web")
async def login(username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user or not auth.verify_password(password, user.hashed_password):
        return templates.TemplateResponse("login.html", {"request": {}, "error": "ຊື່ ຫຼື ລະຫັດຜ່ານບໍ່ຖືກຕ້ອງ"})
    
    access_token = auth.create_access_token(data={"sub": user.username})
    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(key="access_token", value=f"Bearer {access_token}", httponly=True)
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login-web", status_code=302)
    response.delete_cookie(key="access_token")
    return response

# --- 3. Route ສໍາລັບລຶບໂຮງຮຽນ ---
@app.get("/schools/delete/{school_id}")
async def delete_school(
    school_id: int, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # 1. ກວດສອບສິດ: ຕ້ອງເປັນ Admin ເທົ່ານັ້ນຈຶ່ງລຶບໂຮງຮຽນໄດ້
    if current_user.level != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="ທ່ານບໍ່ມີສິດໃນການລຶບຂໍ້ມູນໂຮງຮຽນ"
        )
    
    # 2. ຄົ້ນຫາໂຮງຮຽນທີ່ຕ້ອງການລຶບƒ
    school_to_delete = db.query(models.School).filter(models.School.id == school_id).first()
    
    # 3. ຖ້າບໍ່ພົບໂຮງຮຽນໃຫ້ສົ່ງ 404
    if not school_to_delete:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="ບໍ່ພົບຂໍ້ມູນໂຮງຮຽນທີ່ທ່ານຕ້ອງການລຶບ"
        )
    
    try:
        # 4. ທຳການລຶບ ແລະ Commit ຂໍ້ມູນ
        db.delete(school_to_delete)
        db.commit()
    except Exception as e:
        # ຖ້າເກີດ Error ໃນ Database ໃຫ້ Rollback
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=f"ເກີດຂໍ້ຜິດພາດ: {str(e)}"
        )
    
    # 5. ເມື່ອລຶບສຳເລັດໃຫ້ Redirect ກັບໄປໜ້າລາຍຊື່ໂຮງຮຽນ
    return RedirectResponse(url="/schools", status_code=status.HTTP_302_FOUND)


# --- 2. Route ສໍາລັບບັນທຶກການແກ້ໄຂໂຮງຮຽນ (POST) ---
@app.post("/schools/edit")
async def edit_school(
    school_id: int = Form(...),      # ຮັບ ID ຈາກ Hidden Input ໃນ Form
    name: str = Form(...),
    district: str = Form(...),
    province: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # 1. ກວດສອບສິດ Admin
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    # 2. ຄົ້ນຫາໂຮງຮຽນທີ່ຈະແກ້ໄຂ
    school = db.query(models.School).filter(models.School.id == school_id).first()
    
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    
    try:
        # 3. ອັບເດດຂໍ້ມູນໃໝ່
        school.name = name
        school.district = district
        school.province = province
        
        db.commit() # ບັນທຶກການປ່ຽນແປງ
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
        
    # 4. ສຳເລັດແລ້ວໃຫ້ Redirect ກັບໄປໜ້າລາຍຊື່
    return RedirectResponse(url="/schools", status_code=302)


@app.get("/schools/get/{school_id}")  # ຕ້ອງມີ / ທາງໜ້າ ແລະ ຊື່ໃຫ້ກົງ
async def get_school_data(school_id: int, db: Session = Depends(get_db)):
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    return {
        "id": school.id,
        "name": school.name,
        "district": school.district,
        "province": school.province
    }

@app.get("/documents/delete/{doc_id}")
async def delete_document(
    doc_id: int, 
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    
    if not doc:
        raise HTTPException(status_code=404, detail="ຫາເອກະສານບໍ່ພົບ")

    # 🔒 ກວດສອບຄວາມເປັນເຈົ້າຂອງ ຫຼື ເປັນ Admin
    if doc.owner_id != current_user.id and current_user.level != "admin":
        raise HTTPException(status_code=403, detail="ທ່ານບໍ່ມີສິດລຶບເອກະສານຂອງຜູ້ອື່ນ")

    # ລຶບໄຟລ໌ຕົວຈິງໃນ Disk ນຳ
    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)

    db.delete(doc)
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=302)

@app.post("/documents/edit")
async def edit_document(
    doc_id: int = Form(...),
    title: str = Form(...),
    doc_type: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # 🔒 ກວດສອບສິດກ່ອນແກ້ໄຂ
    if doc.owner_id != current_user.id and current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission to edit this document")

    doc.title = title
    doc.doc_type = doc_type
    db.commit()
    
    return RedirectResponse(url="/dashboard", status_code=302)

@app.get("/documents/get/{doc_id}")
async def get_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="ຫາເອກະສານບໍ່ພົບ")
    return {
        "id": doc.id,
        "title": doc.title,
        "doc_type": doc.doc_type
    }