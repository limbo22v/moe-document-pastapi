from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    level = Column(String)  # admin, ministry, province, district
    province = Column(String, nullable=True)
    district = Column(String, nullable=True)

class School(Base):
    __tablename__ = "schools"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=True)
    name = Column(String)
    district = Column(String)
    province = Column(String)
    # ປ່ຽນເປັນ back_populates ແລ້ວ
    documents = relationship("Document", back_populates="school")

class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    doc_type = Column(String)
    year = Column(String)
    file_path = Column(String)
    uploaded_at = Column(DateTime, default=datetime.now)
    owner_id = Column(Integer, ForeignKey("users.id"))
    school_id = Column(Integer, ForeignKey("schools.id"))
    
    # ປ່ຽນເປັນ back_populates ແລ້ວ
    school = relationship("School", back_populates="documents")
