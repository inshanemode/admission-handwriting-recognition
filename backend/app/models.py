from datetime import datetime
import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UUID, func
from sqlalchemy.orm import relationship

from .core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid())
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="user", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    batches = relationship("UploadBatch", back_populates="user")
    records = relationship("ScholarshipRecord", back_populates="user")
    exports = relationship("ExportFile", back_populates="user")


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid(), index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    batch_name = Column(String(255), nullable=False)
    total_files = Column(Integer, default=0, nullable=False)
    processed_files = Column(Integer, default=0, nullable=False)
    failed_files = Column(Integer, default=0, nullable=False)
    status = Column(String(50), default="PENDING", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="batches")
    records = relationship("ScholarshipRecord", back_populates="batch", cascade="all, delete-orphan")
    exports = relationship("ExportFile", back_populates="batch")


class ScholarshipRecord(Base):
    __tablename__ = "scholarship_records"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid(), index=True)
    batch_id = Column(UUID(as_uuid=True), ForeignKey("upload_batches.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    source_file_name = Column(String(255), nullable=True)
    source_image_path = Column(String(500), nullable=False)
    processed_image_path = Column(String(500), nullable=True)
    student_name = Column(String(255), default="")
    student_id = Column(String(100), default="")
    class_name = Column(String(255), default="")
    faculty = Column(String(255), default="")
    gpa = Column(Numeric(4, 2), nullable=True)
    phone = Column(String(50), default="")
    email = Column(String(255), default="")
    scholarship_type = Column(String(255), default="")
    family_context = Column(Text, default="")
    address = Column(Text, default="")
    note = Column(Text, default="")
    raw_text = Column(Text, default="")
    raw_json = Column(JSON, default=dict)
    uncertain_fields = Column(JSON, default=list, nullable=False)
    status = Column(String(50), default="PENDING", nullable=False)
    processing_error = Column(Text, nullable=True)
    extracted_at = Column(DateTime, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    batch = relationship("UploadBatch", back_populates="records")
    user = relationship("User", back_populates="records")


class ExportFile(Base):
    __tablename__ = "export_files"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid(), index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    batch_id = Column(UUID(as_uuid=True), ForeignKey("upload_batches.id"), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_name = Column(String(255), nullable=False)
    total_records = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="exports")
    batch = relationship("UploadBatch", back_populates="exports")
