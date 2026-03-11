import bcrypt
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
import models
from database import get_db

# --- ຕັ້ງຄ່າຄວາມປອດໄພ ---
SECRET_KEY = "your-secret-key-here"  # ຄວນປ່ຽນເປັນຄ່າທີ່ປອດໄພ
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# --- 1. ລະບົບຈັດການລະຫັດຜ່ານ (ແກ້ໄຂ Error 72 bytes) ---
def get_password_hash(password: str):
    # ປ່ຽນ string ເປັນ bytes ກ່ອນ Hash ເພື່ອຮອງຮັບ Python 3.14
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str):
    try:
        password_bytes = plain_password.encode('utf-8')
        hashed_bytes = hashed_password.encode('utf-8')
        return bcrypt.checkpw(password_bytes, hashed_bytes)
    except Exception:
        return False

# --- 2. ລະບົບສ້າງ Token ---
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

# --- 3. ລະບົບກວດສອບ User (ອ່ານຈາກ Cookie) ---
async def get_current_user(request: Request, db: Session = Depends(get_db)):
    # ດຶງ Token ຈາກ Cookie ທີ່ຊື່ວ່າ 'access_token'
    token_cookie = request.cookies.get("access_token")
    
    if not token_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            detail="ກະລຸນາເຂົ້າສູ່ລະບົບກ່ອນ"
        )
    
    try:
        # ຕັດ Bearer ອອກເພື່ອເອົາ Token
        scheme, token = token_cookie.split(" ")
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="Token ບໍ່ຖືກຕ້ອງ")
    except Exception:
        raise HTTPException(status_code=401, detail="Session ໝົດອາຍຸ, ກະລຸນາ Login ໃໝ່")

    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        raise HTTPException(status_code=401, detail="ບໍ່ພົບຜູ້ໃຊ້ນີ້")
        
    return user