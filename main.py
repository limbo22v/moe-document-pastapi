import os
import shutil
import time
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import List
import pandas as pd
from sqlalchemy.orm import Session

from fastapi import FastAPI, Depends, Request, Form, File, UploadFile, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# 🚨 ເຄຼຍໃຫ້ເຫຼືອການ Import ມາດຕະຖານຊຸດນີ້ ຊຸດດຽວພໍເຈົ້າ:
import models
import auth
import database
from database import engine, get_db

# ໃຊ້ xhtml2pdf ແທນ WeasyPrint ເພື່ອຮອງຮັບ Python 3.14 ຢູ່ Mac ໄດ້ 100%
from xhtml2pdf import pisa
# ສ້າງ Database Tables
models.Base.metadata.create_all(bind=engine)
database.ensure_schema()

app = FastAPI()

# ເຊື່ອມຕໍ່ Static ແລະ Templates
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
templates = Jinja2Templates(directory="templates")

# --- Utility Functions ---
LAO_FONT_PATHS = [
    Path("/System/Library/Fonts/Supplemental/Lao Sangam MN.ttf"),
    Path("/System/Library/Fonts/Supplemental/Lao MN.ttc"),
    Path("/Library/Fonts/Phetsarath OT.ttf"),
]

def get_lao_font_path():
    for font_path in LAO_FONT_PATHS:
        if font_path.exists():
            return font_path
    return None

def pdf_link_callback(uri, rel):
    if uri == "lao-font.ttf":
        font_path = get_lao_font_path()
        if font_path:
            return str(font_path)
    return uri

def get_current_school_year(today: date | None = None):
    today = today or date.today()
    if today.month >= 9:
        return f"{today.year}-{today.year + 1}"
    return f"{today.year - 1}-{today.year}"

def get_school_year_options(extra_years=None):
    current_school_year = get_current_school_year()
    start_year = int(current_school_year.split("-")[0])
    options = [
        current_school_year,
        f"{start_year + 1}-{start_year + 2}",
        f"{start_year - 1}-{start_year}",
    ]
    for year in sorted(extra_years or [], reverse=True):
        if year and year not in options:
            options.append(year)
    return options

def apply_school_scope(query, current_user):
    if current_user.level == "district":
        query = query.filter(models.School.district == current_user.district)
        if current_user.province:
            query = query.filter(models.School.province == current_user.province)
        return query
    if current_user.level == "province":
        return query.filter(models.School.province == current_user.province)
    return query

def can_access_school(school, current_user):
    if current_user.level in ["admin", "ministry"]:
        return True
    if current_user.level == "province":
        return school.province == current_user.province
    if current_user.level == "district":
        if current_user.province and school.province != current_user.province:
            return False
        return school.district == current_user.district
    return False

def can_access_document(doc, current_user):
    return bool(doc and doc.school and can_access_school(doc.school, current_user))

@app.get("/")
async def root():
    return RedirectResponse(url="/login-web")


# --- 1. ລະບົບອອກບົດລາຍງານ (Report Management) ---

@app.get("/reports/export-pdf")
async def export_pdf(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level not in ["district", "province", "ministry", "admin"]:
        raise HTTPException(status_code=403, detail="No permission")
        
    current_school_year = get_current_school_year()
    school_query = db.query(models.School)
    district_name = current_user.district if current_user.district else "ເຊໂປນ"
    province_name = current_user.province if current_user.province else "ສະຫວັນນະເຂດ"
    
    school_query = apply_school_scope(school_query, current_user)
    if current_user.level == "province":
        school_query = school_query.filter(models.School.province == current_user.province)
        district_name = "ທັງໝົດພາຍໃນແຂວງ"
        
    schools = school_query.order_by(models.School.id.asc()).all()

    rows_html = ""
    total_cond1, total_cond2, total_cond3 = 0, 0, 0
    
    for idx, s in enumerate(schools, 1):
        docs = (
            db.query(models.Document)
            .filter(
                models.Document.school_id == s.id,
                models.Document.year == current_school_year,
            )
            .all()
        )
        
        c1 = 1 if any(d.doc_type == "ແຜນຄິດໄລ່ງົບປະມານແລະສັງລວມງົບປະມານທັງໝົດ" for d in docs) else 0
        c2 = 1 if any(d.doc_type == "ແຜນພັດທະນາໂ宏ຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" or d.doc_type == "ແຜນພັດທະນາໂຮງຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" for d in docs) else 0
        c3 = 1 if any(d.doc_type == "ບົດສະຫຼຸບລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" for d in docs) else 0
        
        row_total = c1 + c2 + c3
        row_per = (row_total / 3) * 100
        
        total_cond1 += c1
        total_cond2 += c2
        total_cond3 += c3
        
        school_code = getattr(s, 'code', '-') if getattr(s, 'code', '-') else '-'
        
        rows_html += f"""
        <tr>
            <td style="text-align: center;">{idx}</td>
            <td style="text-align: center;">{school_code}</td>
            <td style="text-align: left; padding-left: 5px;">{s.name}</td>
            <td style="text-align: center;">{c1}</td>
            <td style="text-align: center;">{c2}</td>
            <td style="text-align: center;">{c3}</td>
            <td style="text-align: center; font-weight: bold;">{row_total}</td>
            <td style="text-align: center;">{row_per:.2f}%</td>
        </tr>
        """

    total_schools = len(schools)
    grand_total = total_cond1 + total_cond2 + total_cond3
    avg_percentage = (grand_total / (total_schools * 3) * 100) if total_schools > 0 else 0

    lao_font_path = get_lao_font_path()
    font_face_css = ""
    body_font_family = "sans-serif"
    if lao_font_path:
        font_face_css = """
            @font-face {
                font-family: 'LaoPdfFont';
                src: url('lao-font.ttf');
            }
        """
        body_font_family = "'LaoPdfFont', sans-serif"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            @page {{
                size: A4 portrait;
                margin: 20mm 15mm 20mm 15mm;
            }}
            
            {font_face_css}
            
            body {{
                font-family: {body_font_family};
                font-size: 11pt;
                line-height: 1.4;
                color: #000;
            }}
            .bold {{ font-weight: bold; }}
            .text-center {{ text-align: center; }}
            .header-lao {{ text-align: center; font-size: 12pt; font-weight: bold; }}
            .title {{ text-align: center; font-size: 13pt; font-weight: bold; margin: 20px 0; }}
            table.data-table {{ width: 100%; border-collapse: collapse; font-size: 10pt; margin-top: 15px; }}
            table.data-table th, table.data-table td {{ border: 1px solid black; padding: 6px 4px; }}
            table.data-table th {{ background-color: #f2f2f2; font-weight: bold; }}
            .footer-table {{ width: 100%; margin-top: 40px; border: none; }}
            .footer-table td {{ border: none; padding: 0; }}
        </style>
    </head>
    <body>
        <div class="header-lao">ສາທາລະນະລັດ ປະຊາທິປະໄຕ ປະຊາຊົນລາວ</div>
        <div class="header-lao">ສັນຕິພາບ ເອກະລາດ ປະຊາທິປະໄຕ ເອກະພາບ ວັດທະນະຖາວອນ</div>
        <div class="text-center" style="font-size: 10pt; margin-bottom: 20px;">------• Asking for Sign •------</div>
        
        <table style="width: 100%; border: none;">
            <tr>
                <td style="border: none; text-align: left; vertical-align: top;">
                    <span class="bold">ແຂວງ:</span> {province_name}<br>
                    <span class="bold">ພະແນກສຶກສາທິການ ແລະ ກິລາ</span> ແຂວງ<br>
                    <span class="bold">ຫ້ອງການສຶກສາທິການ ແລະ ກິລາ</span> ເມືອງ {district_name}
                </td>
                <td style="border: none; text-align: right; vertical-align: top;">
                    ເລກທີ: ............/ສກມ.{district_name[:2]}<br>
                    ເມືອງ {district_name}, ວັນທີ: .........................
                </td>
            </tr>
        </table>
        
        <div class="title">
            ບົດສັງລວມການອັບໂຫຼດເອກະສານ 3 ເງື່ອນໄຂ ຮັບເງິນບໍລິຫານສະຖານການສຶກສາ<br>
            ສົກຮຽນ {current_school_year}
        </div>
        
        <table class="data-table">
            <thead>
                <tr>
                    <th rowspan="2" style="width: 6%; text-align: center;">ລໍາດັບ</th>
                    <th rowspan="2" style="width: 15%; text-align: center;">ລະຫັດ</th>
                    <th rowspan="2" style="width: 31%; text-align: center;">ຊື່ໂຮງຮຽນ</th>
                    <th colspan="3" style="text-align: center;">ການອັບໂຫຼດເອກະສານ</th>
                    <th rowspan="2" style="width: 10%; text-align: center;">ລວມຄົບ</th>
                    <th rowspan="2" style="width: 14%; text-align: center;">ຄວາມສຳເລັດ</th>
                </tr>
                <tr>
                    <th style="width: 12%; text-align: center;">ເງື່ອນໄຂ 1</th>
                    <th style="width: 12%; text-align: center;">ເງື່ອນໄຂ 2</th>
                    <th style="width: 12%; text-align: center;">ເງື່ອນໄຂ 3</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
                <tr style="background-color: #e8f4fd; font-weight: bold;">
                    <td colspan="3" style="text-align: left; padding-left: 5px;">ລວມ / ສະເລ່ຍທັງເມືອງ ({total_schools} ແຫ່ງ)</td>
                    <td style="text-align: center;">{total_cond1}</td>
                    <td style="text-align: center;">{total_cond2}</td>
                    <td style="text-align: center;">{total_cond3}</td>
                    <td style="text-align: center;">{grand_total}</td>
                    <td style="text-align: center;">{avg_percentage:.2f}%</td>
                </tr>
            </tbody>
        </table>
        
        <table class="footer-table">
            <tr>
                <td style="width: 55%;"></td>
                <td style="width: 45%; text-align: center;">
                    <p>ເມືອງ {district_name}, ວັນທີ .........................</p>
                    <p class="bold" style="margin-top: 5px;">ຫ້ອງການສຶກສາທິການ ແລະ ກິລາ ເມືອງ</p>
                    <br><br><br><br>
                    <p class="bold">( ເຊັນ ແລະ ປະທັບຕາ )</p>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """
    
    pdf_output = BytesIO()
    pisa_status = pisa.CreatePDF(
        BytesIO(html_content.encode("utf-8")),
        pdf_output,
        encoding="utf-8",
        link_callback=pdf_link_callback,
    )
    if pisa_status.err:
        raise HTTPException(status_code=500, detail="PDF export failed")
    pdf_output.seek(0)
    
    headers = {
        'Content-Disposition': 'attachment; filename="moe_report_3_conditions.pdf"'
    }
    return StreamingResponse(pdf_output, media_type="application/pdf", headers=headers)

@app.get("/reports/export-excel")
async def export_excel(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    try:
        # 1. ດຶງຂໍ້ມູນໂຮງຮຽນ ພ້ອມກັ່ນຕອງຕາມ Level ຂອງຜູ້ໃຊ້
        school_query = db.query(models.School)
        school_query = apply_school_scope(school_query, current_user)
            
        schools = school_query.order_by(models.School.id.asc()).all()

        # 2. ຈັດກຽມຂໍ້ມູນລາຍງານ
        data = []
        for idx, s in enumerate(schools, 1):
            docs = (
                db.query(models.Document)
                .filter(
                    models.Document.school_id == s.id,
                    models.Document.year == get_current_school_year(),
                )
                .all()
            )
            
            # ກວດເຊັກແຕ່ລະເງື່ອນໄຂ (ຮອງຮັບທັງຊື່ທີ່ມີ ໂຮງຮຽນ ແລະ ໂ宏ຮຽນ ປ້ອງກັນ typo)
            has_cond1 = any(d.doc_type == "ແຜນຄິດໄລ່ງົບປະມານແລະສັງລວມງົບປະມານທັງໝົດ" for d in docs)
            has_cond2 = any(d.doc_type == "ແຜນພັດທະນາໂຮງຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" or d.doc_type == "ແຜນພັດທະນາໂ宏ຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" for d in docs)
            has_cond3 = any(d.doc_type == "ບົດສະຫຼຸບລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ" for d in docs)
            
            # ແປງເປັນຕົວເລກ 1 ຫຼື 0 ຕາມຟອມກະຊວງ
            cond1 = 1 if has_cond1 else 0
            cond2 = 1 if has_cond2 else 0
            cond3 = 1 if has_cond3 else 0
            
            total_uploaded = cond1 + cond2 + cond3
            percentage = f"{(total_uploaded / 3) * 100:.2f}%"
            
            # ກວດເຊັກລະຫັດໂຮງຮຽນ ຖ້າບໍ່ມີໃຫ້ໃສ່ '-'
            school_code = getattr(s, 'code', '-') if getattr(s, 'code', '-') else '-'

            data.append({
                "ລຳດັບ": idx,
                "ລະຫັດໂຮງຮຽນ": school_code,
                "ຊື່ໂຮງຮຽນ": s.name,
                "ເມືອງ": s.district,
                "ແຂວງ": s.province,
                "ເງື່ອນໄຂ 1 (ແຜນງົບປະມານ)": cond1,
                "ເງື່ອນໄຂ 2 (ແຜນພັດທະນາ)": cond2,
                "ເງື່ອນໄຂ 3 (ບົດສະຫຼຸບລາຍຈ່າຍ)": cond3,
                "ລວມຄົບ": total_uploaded,
                "% ຄວາມສຳເລັດ": percentage
            })

        # 3. ແປງຂໍ້ມູນເປັນ Excel ໂດຍໃຊ້ Pandas
        df = pd.DataFrame(data)
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='ລາຍງານ 3 ເງື່ອນໄຂ')
        output.seek(0)

        # 4. ສົ່ງໄຟລ໌ໃຫ້ດາວໂຫຼດ (🚨 ໃຊ້ຊື່ພາສາອັງກິດລ້ວນ ປ້ອງກັນ UnicodeEncodeError)
        headers = {
            'Content-Disposition': 'attachment; filename="moe_report_3_conditions.xlsx"'
        }
        return StreamingResponse(
            output, 
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 
            headers=headers
        )
        
    except Exception as e:
        print("❌ [EXPORT EXCEL ERROR]:", str(e))
        raise HTTPException(status_code=500, detail=f"ເກີດຂໍ້ຜິດພາດໃນການສ້າງ Excel: {str(e)}")

# --- 2. ລະບົບຈັດການຜູ້ໃຊ້ (User Management) ---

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
    username: str = Form(...), password: str = Form(...), level: str = Form(...),
    province: str = Form(None), district: str = Form(None), db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    existing_user = db.query(models.User).filter(models.User.username == username).first()
    if existing_user:
        return RedirectResponse(url="/users?error=Username already exists", status_code=303)

    if level in ["admin", "ministry"]:
        province, district = None, None
    elif level == "province":
        district = None

    hashed_pwd = auth.get_password_hash(password)
    new_user = models.User(
        username=username, hashed_password=hashed_pwd, level=level,
        province=province, district=district
    )
    db.add(new_user)
    db.commit()
    return RedirectResponse(url="/users", status_code=302)

@app.post("/users/edit")
async def edit_user(
    user_id: int = Form(...), username: str = Form(...), level: str = Form(...),
    province: str = Form(None), district: str = Form(None), db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user:
        user.username = username
        user.level = level
        user.province = province if level not in ["admin", "ministry"] else None
        user.district = district if level == "district" else None
        db.commit()
    return RedirectResponse(url="/users", status_code=302)

@app.get("/users/get/{user_id}")
async def get_user_data(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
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


# --- 3. ລະບົບຈັດການໂຮງຮຽນ (School Management - ເວີຊັນແຍກຊັ້ນຮຽນ) ---


@app.get("/schools", response_class=HTMLResponse)
async def manage_schools(request: Request, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level not in ["admin", "ministry", "province", "district"]:
        return RedirectResponse(url="/dashboard")
    schools = apply_school_scope(db.query(models.School), current_user).order_by(models.School.id.desc()).all()
    return templates.TemplateResponse(
        request=request, name="schools.html", context={"schools": schools, "user": current_user}
    )

@app.post("/schools/add")
async def add_school(
    code: str = Form(...), 
    name: str = Form(...), 
    district: str = Form(...), 
    province: str = Form(...),
    level_type: str = Form(...), # 🚨 ຮັບຄ່າຊັ້ນຮຽນເພີ່ມຈາກຟອມ
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    exists = db.query(models.School).filter(models.School.code == code).first()
    if exists:
        return RedirectResponse(url="/schools?error=School code already exists", status_code=303)

    # ບັນທຶກລົງ Database ພ້ອມຟີວ level_type
    new_school = models.School(code=code, name=name, district=district, province=province, level_type=level_type)
    db.add(new_school)
    db.commit()
    return RedirectResponse(url="/schools", status_code=303)

@app.post("/schools/edit")
async def edit_school(
    school_id: int = Form(...), 
    code: str = Form(...), 
    name: str = Form(...), 
    district: str = Form(...), 
    province: str = Form(...),
    level_type: str = Form(...), # 🚨 ຮັບຄ່າຊັ້ນຮຽນເພີ່ມໃນຕອນແກ້ໄຂ
    db: Session = Depends(get_db), 
    current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    
    try:
        school.code = code
        school.name = name
        school.district = district
        school.province = province
        school.level_type = level_type # 🚨 ອັບເດດຄ່າຊັ້ນຮຽນໃໝ່
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
        
    return RedirectResponse(url="/schools", status_code=303)

@app.get("/schools/get/{school_id}")
async def get_school_data(
    school_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    if current_user.level != "admin" and not can_access_school(school, current_user):
        raise HTTPException(status_code=403, detail="No permission")
    # 🚨 ສົ່ງຄ່າ level_type ກັບໄປໃຫ້ JavaScript ເອົາໄປຢອດໃສ່ Modal Form ແກ້ໄຂ
    return {
        "id": school.id, 
        "code": school.code, 
        "name": school.name, 
        "district": school.district, 
        "province": school.province,
        "level_type": school.level_type
    }

@app.get("/schools/delete/{school_id}")
async def delete_school(school_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    
    school_to_delete = db.query(models.School).filter(models.School.id == school_id).first()
    if not school_to_delete:
        raise HTTPException(status_code=404, detail="School not found")
    
    try:
        db.delete(school_to_delete)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
    return RedirectResponse(url="/schools", status_code=303)

@app.post("/schools/upload-excel")
async def upload_schools_excel(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="ກະລຸນາເລືອກໄຟລ໌ Excel ເທົ່ານັ້ນ")
    try:
        contents = await file.read()
        df = pd.read_excel(BytesIO(contents))
        for index, row in df.iterrows():
            school_code = row.get('ລະຫັດໂຮງຮຽນ')
            school_name = row.get('ຊື່ໂຮງຮຽນ')
            district = row.get('ເມືອງ')
            province = row.get('ແຂວງ')
            level_type = row.get('ຊັ້ນຮຽນ') # 🚨 ດຶງຂໍ້ມູນຄໍລຳ "ຊັ້ນຮຽນ" ຈາກ Excel ເພີ່ມຕື່ມ
            
            school_code = str(school_code).strip() if pd.notna(school_code) else ""
            school_name = str(school_name).strip() if pd.notna(school_name) else ""
            district = str(district).strip() if pd.notna(district) else ""
            province = str(province).strip() if pd.notna(province) else ""
            # ຖ້າໃນ Excel ບໍ່ມີຄ່າຊັ້ນຮຽນ ໃຫ້ກຳນົດເປັນ "ມັດທະຍົມ" ໄວ້ກ່ອນເປັນຄ່າມາດຕະຖານ
            level_type = str(level_type).strip() if pd.notna(level_type) else "ມັດທະຍົມ"
            
            if school_name and school_name != 'nan' and school_name != '':
                exists = db.query(models.School).filter(models.School.code == school_code).first() if school_code else db.query(models.School).filter(models.School.name == school_name).first()
                if not exists:
                    new_school = models.School(
                        code=school_code, 
                        name=school_name, 
                        district=district, 
                        province=province,
                        level_type=level_type # 🚨 ບັນທຶກຄ່າຊັ້ນຮຽນທີ່ອ່ານໄດ້ຈາກ Excel
                    )
                    db.add(new_school)
        db.commit()
        return RedirectResponse(url="/schools", status_code=303)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"ເກີດຂໍ້ຜິດພາດ: {str(e)}")
# --- 4. ລະບົບເອກະສານ ແລະ ແຜງຄວບຄຸມ (Document & Dashboard) ---

@app.get("/upload")
async def upload_page(request: Request, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    if current_user.level not in ["district", "admin"]:
        return RedirectResponse(url="/dashboard?error=No permission to upload")
        
    school_query = db.query(models.School)
    school_query = apply_school_scope(school_query, current_user)
        
    schools = school_query.order_by(models.School.name.asc()).all()
    return templates.TemplateResponse(
        request=request,
        name="upload.html",
        context={
            "schools": schools,
            "user": current_user,
            "current_school_year": get_current_school_year(),
            "school_year_options": get_school_year_options(),
        },
    )

@app.post("/upload")
async def handle_upload(
    school_id: int = Form(...), doc_type: str = Form(...), year: str = Form(...), file: UploadFile = File(...),
    db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)
):
    if current_user.level not in ["district", "admin"]:
        raise HTTPException(status_code=403, detail="No permission")
        
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    if current_user.level == "district" and not can_access_school(school, current_user):
        raise HTTPException(status_code=403, detail="No permission to upload for this school")
        
    auto_title = f"{doc_type} - {school.name} ({year})"
    upload_dir = "uploads"
    os.makedirs(upload_dir, exist_ok=True)
    
    filename = f"{int(time.time())}_{file.filename}"
    file_path = os.path.join(upload_dir, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    new_doc = models.Document(
        title=auto_title, doc_type=doc_type, file_path=file_path,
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

    query = apply_school_scope(query, current_user)
    school_count_query = apply_school_scope(school_count_query, current_user)

    if year: query = query.filter(models.Document.year == year)
    if doc_type: query = query.filter(models.Document.doc_type == doc_type)
    if province and current_user.level in ["admin", "ministry"]: query = query.filter(models.School.province == province)
    if province and current_user.level in ["admin", "ministry"]: school_count_query = school_count_query.filter(models.School.province == province)
    if district and current_user.level != "district": query = query.filter(models.School.district == district)
    if district and current_user.level != "district": school_count_query = school_count_query.filter(models.School.district == district)

    documents = query.order_by(models.Document.id.desc()).all()
    existing_years_query = apply_school_scope(db.query(models.Document.year).join(models.School), current_user)
    existing_years = [row[0] for row in existing_years_query.distinct().all()]
    
    chart_labels = ["ແຜນຄິດໄລ່ງົບປະມານແລະສັງລວມງົບປະມານທັງໝົດ", "ແຜນພັດທະນາໂຮງຮຽນແລະແຜນລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ", "ບົດສະຫຼຸບລາຍຈ່າຍງົບປະມານປະຈຳສົກຮຽນ"]
    chart_query = apply_school_scope(db.query(models.Document).join(models.School), current_user)
    chart_query = chart_query.filter(models.Document.year == get_current_school_year())
    if province and current_user.level in ["admin", "ministry"]:
        chart_query = chart_query.filter(models.School.province == province)
    if district and current_user.level != "district":
        chart_query = chart_query.filter(models.School.district == district)
    chart_documents = chart_query.all()
    chart_counts = [len([d for d in chart_documents if d.doc_type == label]) for label in chart_labels]

    return templates.TemplateResponse(
        request=request, name="dashboard.html",
        context={
            "documents": documents, "chart_data": chart_counts, "total_docs": len(documents),
            "total_schools": school_count_query.count(), "user": current_user,
            "current_school_year": get_current_school_year(),
            "school_year_options": get_school_year_options(existing_years),
        }
    )

@app.get("/documents/delete/{doc_id}")
async def delete_document(doc_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="ຫາເອກະສານບໍ່ພົບ")
    if not can_access_document(doc, current_user):
        raise HTTPException(status_code=403, detail="No permission")

    if doc.owner_id != current_user.id and current_user.level != "admin":
        raise HTTPException(status_code=403, detail="ທ່ານບໍ່ມີສິດລຶບເອກະສານ")

    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)

    db.delete(doc)
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=302)

@app.post("/documents/edit")
async def edit_document(doc_id: int = Form(...), title: str = Form(...), doc_type: str = Form(...), db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(doc, current_user):
        raise HTTPException(status_code=403, detail="No permission")

    if doc.owner_id != current_user.id and current_user.level != "admin":
        raise HTTPException(status_code=403, detail="No permission")

    doc.title = title
    doc.doc_type = doc_type
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=302)

@app.get("/documents/get/{doc_id}")
async def get_document(
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="ຫາເອກະສານບໍ່ພົບ")
    if not can_access_document(doc, current_user):
        raise HTTPException(status_code=403, detail="No permission")
    return {"id": doc.id, "title": doc.title, "doc_type": doc.doc_type}


# --- 5. ລະບົບ Authentication ---

@app.get("/login-web", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.post("/login-web")
async def login(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user or not auth.verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "ຊື່ຜູ້ໃຊ້ ຫຼື ລະຫັດຜ່ານບໍ່ຖືກຕ້ອງ"},
            status_code=401,
        )
    
    access_token = auth.create_access_token(data={"sub": user.username})
    response = RedirectResponse(url="/dashboard", status_code=302)
    response.set_cookie(key="access_token", value=f"Bearer {access_token}", httponly=True)
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login-web", status_code=302)
    response.delete_cookie(key="access_token")
    return response
