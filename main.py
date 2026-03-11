
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import models, auth, database
import os
import shutil
from fastapi import FastAPI, Depends, Request, Form, File, UploadFile, status
from fastapi.responses import RedirectResponse
from fastapi import status


from database import engine, get_db

# ... ສ່ວນທີ່ເຫຼືອຂອງ Code ...

app = FastAPI()

# ເຊື່ອມຕໍ່ Static ແລະ Templates
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
templates = Jinja2Templates(directory="templates")
@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    year: str = None,
    doc_type: str = None,
    province: str = None,
    district: str = None,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # 1. ກັ່ນຕອງຂໍ້ມູນຕາມ Search
    query = db.query(models.Document).join(models.School)
    if year:
        query = query.filter(models.Document.year == year)
    if doc_type:
        query = query.filter(models.Document.doc_type == doc_type)
    if province:
        query = query.filter(models.School.province == province)
    if district:
        query = query.filter(models.School.district == district)

    documents = query.all()

    # 2. ສ້າງຂໍ້ມູນ chart_data (ຫ້າມລືມສ່ວນນີ້!)
    # ເຮົາຈະນັບຈຳນວນເອກະສານແຍກຕາມປະເພດ
    chart_data = {
        "ແຜນການ": len([d for d in documents if d.doc_type == "ແຜນການ"]),
        "ບົດສະຫຼຸບ": len([d for d in documents if d.doc_type == "ບົດສະຫຼຸບ"]),
        "ຄຳສັ່ງ": len([d for d in documents if d.doc_type == "ຄຳສັ່ງ"])
    }

    # 3. ສົ່ງໄປຫາ Template
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "documents": documents,
        "chart_data": chart_data,  # <--- ຊື່ບ່ອນນີ້ຕ້ອງກົງກັບໃນ HTML
        "total_docs": len(documents),
        "total_schools": db.query(models.School).count(),
        "user": current_user
    })

@app.get("/")
async def root():
    return RedirectResponse(url="/login-web")

# --- 1. ເພີ່ມຜູ້ໃຊ້ໃໝ່ ---
@app.post("/users/add")
async def add_user(
    username: str = Form(...),
    password: str = Form(...),
    level: str = Form(...),
    province: str = Form(None),
    district: str = Form(None),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    # ກວດສອບວ່າ Username ຊໍ້າກັນບໍ່
    existing_user = db.query(models.User).filter(models.User.username == username).first()
    if existing_user:
        return RedirectResponse(url="/users?error=Username already exists", status_code=303)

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

# --- 2. ລຶບຜູ້ໃຊ້ ---
@app.get("/users/delete/{user_id}")
async def delete_user(
    user_id: int, 
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    user_to_delete = db.query(models.User).filter(models.User.id == user_id).first()
    if user_to_delete and user_to_delete.username != "admin": # ຫ້າມລຶບ Admin ຫຼັກ
        db.delete(user_to_delete)
        db.commit()
    return RedirectResponse(url="/users", status_code=302)

# --- 1. Route ສໍາລັບດຶງຂໍ້ມູນ User (API ເລັກໆ ສໍາລັບ JavaScript ດຶງໄປໃສ່ Modal) ---
@app.get("/users/get/{user_id}")
async def get_user_data(user_id: int, db: Session = Depends(database.get_db)):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": user.id,
        "username": user.username,
        "level": user.level,
        "province": user.province,
        "district": user.district
    }

# --- 2. Route ສໍາລັບບັນທຶກການແກ້ໄຂ (POST) ---
@app.post("/users/edit")
async def edit_user(
    user_id: int = Form(...),
    username: str = Form(...),
    level: str = Form(...),
    province: str = Form(None),
    district: str = Form(None),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user:
        user.username = username
        user.level = level
        user.province = province
        user.district = district
        db.commit()
    return RedirectResponse(url="/users", status_code=302)


# --- ຟັງຊັນຮັບຂໍ້ມູນເພີ່ມໂຮງຮຽນໃໝ່ ---
@app.post("/schools/add")
async def add_school(
    name: str = Form(...),
    district: str = Form(...),
    province: str = Form(...),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # ກວດສອບສິດ Admin ກ່ອນ
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="ຂໍອະໄພ, ທ່ານບໍ່ມີສິດຈັດການສ່ວນນີ້")

    new_school = models.School(
        name=name,
        district=district,
        province=province
    )
    db.add(new_school)
    db.commit()
    # ເມື່ອເພີ່ມແລ້ວ ໃຫ້ກັບໄປໜ້າລາຍຊື່ໂຮງຮຽນ
    return RedirectResponse(url="/schools", status_code=302)


# --- ໜ້າຈັດການໂຮງຮຽນ (Schools) ---
@app.get("/schools", response_class=HTMLResponse)
async def manage_schools(request: Request, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        return RedirectResponse(url="/dashboard")
    schools = db.query(models.School).all()
    return templates.TemplateResponse("schools.html", {"request": request, "schools": schools, "user": current_user})

# --- 1. Route ສໍາລັບດຶງຂໍ້ມູນໂຮງຮຽນ (JSON) ---
@app.get("/schools/get/{school_id}")
async def get_school_data(school_id: int, db: Session = Depends(database.get_db)):
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    return {
        "id": school.id,
        "name": school.name,
        "district": school.district,
        "province": school.province
    }

# --- 2. Route ສໍາລັບບັນທຶກການແກ້ໄຂໂຮງຮຽນ ---
@app.post("/schools/edit")
async def edit_school(
    school_id: int = Form(...),
    name: str = Form(...),
    district: str = Form(...),
    province: str = Form(...),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if school:
        school.name = name
        school.district = district
        school.province = province
        db.commit()
    return RedirectResponse(url="/schools", status_code=302)

# --- 3. Route ສໍາລັບລຶບໂຮງຮຽນ ---
@app.get("/schools/delete/{school_id}")
async def delete_school(
    school_id: int, 
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    school_to_delete = db.query(models.School).filter(models.School.id == school_id).first()
    if school_to_delete:
        db.delete(school_to_delete)
        db.commit()
    return RedirectResponse(url="/schools", status_code=302)

# --- ໜ້າອັບໂຫລດເອກະສານ (Upload) ---
@app.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level not in ["admin", "district"]:
        return RedirectResponse(url="/dashboard")
    schools = db.query(models.School).all()
    return templates.TemplateResponse("upload.html", {"request": request, "schools": schools, "user": current_user})

# --- ຟັງຊັນຮັບໄຟລ໌ອັບໂຫລດ ---
@app.post("/upload")
async def handle_upload(
    title: str = Form(...),
    doc_type: str = Form(...),
    school_id: int = Form(...),
    year: str = Form(...), # ຮັບຄ່າປີຈາກຟອມໃໝ່
    file: UploadFile = File(...),
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    # 1. ສ້າງ Folder ສຳລັບເກັບໄຟລ໌
    upload_dir = "uploads"
    os.makedirs(upload_dir, exist_ok=True)
    
    # 2. ກຳນົດ file_path (ຈຸດນີ້ຄືຈຸດທີ່ Error ຖ້າບໍ່ມີ ຫຼື ພິມຜິດ)
    file_path = os.path.join(upload_dir, file.filename)
    
    # 3. ບັນທຶກໄຟລ໌ລົງໃນ Disk
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # 4. ບັນທຶກຂໍ້ມູນລົງ Database
    new_doc = models.Document(
        title=title,
        doc_type=doc_type,
        file_path=file_path,  # ໃຊ້ຕົວປ່ຽນທີ່ກຳນົດໄວ້ຂ້າງເທິງ
        school_id=school_id,
        owner_id=current_user.id,
        year=year  # ບັນທຶກປີທີ່ເລືອກຈາກຟອມ
    )
    db.add(new_doc)
    db.commit()
    
    return RedirectResponse(url="/dashboard", status_code=302)

@app.get("/users", response_class=HTMLResponse)
async def manage_users(request: Request, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        return RedirectResponse(url="/dashboard")
    
    users = db.query(models.User).all()
    return templates.TemplateResponse("users.html", {"request": request, "users": users, "user": current_user})

# --- ລະບົບ LOGIN (ແກ້ໄຂໃຫ້ກົງກັບ /login-web) ---
@app.get("/login-web", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/logout")
async def logout():
    # 1. ສ້າງການຕອບສະໜອງ (Response) ໃຫ້ Redirect ໄປໜ້າ Login (Path "/")
    response = RedirectResponse(url="/login-web", status_code=status.HTTP_302_FOUND)
    
    # 2. ສັ່ງລຶບ Cookie ທີ່ເກັບ JWT Token ອອກຈາກ Browser
    # ໝາຍເຫດ: ຊື່ "access_token" ຕ້ອງກົງກັບທີ່ເຮົາຕັ້ງໄວ້ໃນ auth.py
    response.delete_cookie(key="access_token")
    
    return response

@app.post("/login-web")
async def login(username: str = Form(...), password: str = Form(...), db: Session = Depends(database.get_db)):
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user or not auth.verify_password(password, user.hashed_password):
        return templates.TemplateResponse("login.html", {"request": {}, "error": "ຊື່ ຫຼື ລະຫັດຜ່ານບໍ່ຖືກຕ້ອງ"})
    
    access_token = auth.create_access_token(data={"sub": user.username})
    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(key="access_token", value=f"Bearer {access_token}", httponly=True)
    return response

# --- ໜ້າ DASHBOARD (ກອງຂໍ້ມູນ ແລະ ກຽມ Chart) ---
@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    query = db.query(models.Document)
    
    # ກອງຂໍ້ມູນຕາມສິດ (ເມືອງ/ແຂວງ/Admin)
    if current_user.level == "district":
        query = query.join(models.School).filter(models.School.district == current_user.district)
    
    docs = query.order_by(models.Document.id.desc()).all()
    
    # ນັບຂໍ້ມູນສຳລັບ Chart
    chart_data = [
        query.filter(models.Document.doc_type == "ແຜນການ").count(),
        query.filter(models.Document.doc_type == "ບົດສະຫຼຸບ").count(),
        query.filter(models.Document.doc_type == "ຄຳສັ່ງ").count()
    ]

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "documents": docs,
        "user": current_user,
        "chart_data": chart_data,
        "total_docs": len(docs),
        "total_schools": db.query(models.School).count() # ແກ້ໃຫ້ຂຶ້ນຈຳນວນແທ້
    })