import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models import ScholarshipRecord
from ..routers.auth import get_current_user
from ..schemas import RecordRead, RecordUpdate
from ..services.form_fields import apply_form_data_to_record, form_data_from_record
from ..services.image_processing import preprocess_image
from ..services.storage import public_media_path
from ..services.vision import extract_scholarship_data

router = APIRouter(prefix="/api/records", tags=["records"])


def _parse_gpa(value):
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _to_schema(record: ScholarshipRecord) -> RecordRead:
    raw_json = record.raw_json
    if isinstance(raw_json, str):
        try:
            raw_json = json.loads(raw_json)
        except json.JSONDecodeError:
            raw_json = {}
    uncertain_fields = record.uncertain_fields
    if isinstance(uncertain_fields, str):
        try:
            uncertain_fields = json.loads(uncertain_fields)
        except json.JSONDecodeError:
            uncertain_fields = []
    form_data = form_data_from_record(record)
    return RecordRead(
        id=record.id,
        batch_id=record.batch_id,
        user_id=record.user_id,
        source_image_path=record.source_image_path,
        processed_image_path=record.processed_image_path,
        student_name=form_data["student_name"],
        date_of_birth=form_data["date_of_birth"],
        permanent_address=form_data["permanent_address"],
        ward_commune=form_data["ward_commune"],
        province_city=form_data["province_city"],
        high_school=form_data["high_school"],
        interested_major=form_data["interested_major"],
        aspiration_1=form_data["aspiration_1"],
        aspiration_2=form_data["aspiration_2"],
        aspiration_3=form_data["aspiration_3"],
        student_id=record.student_id,
        class_name=record.class_name,
        faculty=record.faculty,
        gpa="" if record.gpa is None else str(record.gpa),
        phone=form_data["phone"],
        email=form_data["email"],
        scholarship_type=record.scholarship_type,
        family_context=record.family_context,
        address=record.address,
        note=form_data["note"],
        raw_text=record.raw_text,
        raw_json=raw_json,
        uncertain_fields=uncertain_fields or [],
        validation_errors=raw_json.get("validation_errors", []) if isinstance(raw_json, dict) else [],
        risk_fields=raw_json.get("risk_fields", []) if isinstance(raw_json, dict) else [],
        conflict_fields=raw_json.get("conflict_fields", []) if isinstance(raw_json, dict) else [],
        reread_fields=raw_json.get("reread_fields", []) if isinstance(raw_json, dict) else [],
        status=record.status,
        processing_error=record.processing_error,
        reviewed_at=record.reviewed_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
        source_image_url=public_media_path(record.source_image_path),
        processed_image_url=public_media_path(record.processed_image_path) if record.processed_image_path else None,
    )


@router.get("", response_model=list[RecordRead])
def list_records(batch_id: UUID | None = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    query = db.query(ScholarshipRecord).filter(ScholarshipRecord.user_id == current_user.id)
    if batch_id is not None:
        query = query.filter(ScholarshipRecord.batch_id == batch_id)
    records = query.order_by(ScholarshipRecord.created_at.desc()).all()
    return [_to_schema(record) for record in records]


@router.get("/{record_id}", response_model=RecordRead)
def get_record(record_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(ScholarshipRecord).filter(ScholarshipRecord.id == record_id, ScholarshipRecord.user_id == current_user.id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    return _to_schema(record)


@router.put("/{record_id}", response_model=RecordRead)
def update_record(record_id: UUID, payload: RecordUpdate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(ScholarshipRecord).filter(ScholarshipRecord.id == record_id, ScholarshipRecord.user_id == current_user.id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    updates = payload.model_dump(exclude_unset=True)
    if updates:
        form_data = form_data_from_record(record)
        for key, value in updates.items():
            if key in form_data and value is not None:
                form_data[key] = value
        if "uncertain_fields" in updates and updates["uncertain_fields"] is not None:
            form_data["uncertain_fields"] = updates["uncertain_fields"]
        apply_form_data_to_record(record, form_data)

    for key, value in updates.items():
        if key == "gpa":
            setattr(record, key, _parse_gpa(value))
        elif key == "status" and value == "REVIEWED":
            setattr(record, "reviewed_at", datetime.utcnow())
            setattr(record, key, value)
        elif key not in form_data_from_record(record) and key != "uncertain_fields" and value is not None:
            setattr(record, key, value)

    if updates and payload.status is None and record.status not in {"FAILED", "EXPORTED"}:
        record.status = "REVIEWED"
        record.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(record)
    return _to_schema(record)


@router.post("/{record_id}/reprocess", response_model=RecordRead)
def reprocess_record(record_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(ScholarshipRecord).filter(ScholarshipRecord.id == record_id, ScholarshipRecord.user_id == current_user.id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    try:
        processed_path = preprocess_image(record.source_image_path)
        extracted = extract_scholarship_data(record.source_image_path, processed_path)
        record.processed_image_path = processed_path
        record.processing_error = extracted.get("processing_error")
        if record.processing_error:
            record.status = "NEEDS_REVIEW"
            record.extracted_at = datetime.utcnow()
            db.commit()
            db.refresh(record)
            return _to_schema(record)

        record.raw_text = extracted.get("raw_text", "")
        apply_form_data_to_record(record, extracted)
        record.status = "NEEDS_REVIEW" if extracted.get("uncertain_fields") else "EXTRACTED"
        record.extracted_at = datetime.utcnow()
    except Exception as exc:
        record.status = "FAILED"
        record.processing_error = str(exc)
    db.commit()
    db.refresh(record)
    return _to_schema(record)


@router.delete("/{record_id}")
def delete_record(record_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(ScholarshipRecord).filter(ScholarshipRecord.id == record_id, ScholarshipRecord.user_id == current_user.id).first()
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    db.delete(record)
    db.commit()
    return {"message": "Record deleted"}
