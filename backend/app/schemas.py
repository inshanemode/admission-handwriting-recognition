from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    full_name: str
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    full_name: str
    email: EmailStr
    role: str


class UserRead(BaseModel):
    id: UUID | int
    full_name: str
    email: EmailStr
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class BatchCreate(BaseModel):
    batch_name: str


class BatchRead(BaseModel):
    id: UUID | int
    user_id: UUID | int
    batch_name: str
    total_files: int
    processed_files: int
    failed_files: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class RecordUpdate(BaseModel):
    student_name: Optional[str] = None
    date_of_birth: Optional[str] = None
    class_name: Optional[str] = None
    faculty: Optional[str] = None
    gpa: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    permanent_address: Optional[str] = None
    ward_commune: Optional[str] = None
    province_city: Optional[str] = None
    high_school: Optional[str] = None
    interested_major: Optional[str] = None
    aspiration_1: Optional[str] = None
    aspiration_2: Optional[str] = None
    aspiration_3: Optional[str] = None
    student_id: Optional[str] = None
    scholarship_type: Optional[str] = None
    family_context: Optional[str] = None
    address: Optional[str] = None
    note: Optional[str] = None
    uncertain_fields: Optional[list[str]] = None
    status: Optional[str] = None


class RecordRead(BaseModel):
    id: UUID | int
    batch_id: UUID | int
    user_id: UUID | int
    source_image_path: str
    processed_image_path: Optional[str] = None
    student_name: str
    date_of_birth: str = ""
    permanent_address: str = ""
    ward_commune: str = ""
    province_city: str = ""
    high_school: str = ""
    interested_major: str = ""
    aspiration_1: str = ""
    aspiration_2: str = ""
    aspiration_3: str = ""
    student_id: str
    class_name: str
    faculty: str
    gpa: str
    phone: str
    email: str
    scholarship_type: str
    family_context: str
    address: str
    note: str
    raw_text: str
    raw_json: Any
    uncertain_fields: list[str]
    validation_errors: list[str] = Field(default_factory=list)
    risk_fields: list[str] = Field(default_factory=list)
    conflict_fields: list[str] = Field(default_factory=list)
    reread_fields: list[str] = Field(default_factory=list)
    status: str
    processing_error: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    source_image_url: str
    processed_image_url: Optional[str] = None

    class Config:
        from_attributes = True


class ExportRead(BaseModel):
    id: UUID | int
    user_id: UUID | int
    batch_id: UUID | int
    file_path: str
    file_name: str
    total_records: int
    created_at: datetime
    download_url: str

    class Config:
        from_attributes = True


class BatchResponse(BaseModel):
    batch: BatchRead
    records: list[RecordRead]


class APIMessage(BaseModel):
    message: str
