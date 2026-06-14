import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..models import ScholarshipRecord, UploadBatch
from ..routers.auth import get_current_user
from ..schemas import BatchRead, BatchResponse, RecordRead
from ..services.form_fields import apply_form_data_to_record, form_data_from_record
from ..services.image_processing import preprocess_image
from ..services.pdf_processing import pdf_to_images
from ..services.storage import public_media_path, save_upload_file
from ..services.vision import extract_scholarship_data

router = APIRouter(prefix="/api/batches", tags=["batches"])


def _record_to_schema(record: ScholarshipRecord) -> RecordRead:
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


@router.post("", response_model=BatchResponse)
async def create_batch(
    batch_name: str = Form(...),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one file is required")

    batch = UploadBatch(
        user_id=current_user.id,
        batch_name=batch_name,
        total_files=len(files),
        processed_files=0,
        failed_files=0,
        status="PROCESSING",
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    needs_review = False
    for index, upload in enumerate(files, start=1):
        try:
            safe_name = f"batch_{batch.id}_{index}_{Path(upload.filename or 'image').name}"
            source_path = Path(settings.upload_dir) / safe_name
            save_upload_file(upload, source_path)
            source_images = pdf_to_images(str(source_path)) if source_path.suffix.lower() == ".pdf" else [str(source_path)]
            batch.total_files += len(source_images) - 1

            for page_index, image_path in enumerate(source_images, start=1):
                processed_path = preprocess_image(image_path)
                extracted = extract_scholarship_data(image_path, processed_path)

                record = ScholarshipRecord(
                    batch_id=batch.id,
                    user_id=current_user.id,
                    source_file_name=Path(upload.filename or "image").name,
                    source_image_path=image_path,
                    processed_image_path=processed_path,
                    raw_text=extracted.get("raw_text", ""),
                    raw_json=extracted,
                    uncertain_fields=extracted.get("uncertain_fields", []),
                    status="NEEDS_REVIEW" if extracted.get("uncertain_fields") else "EXTRACTED",
                    processing_error=extracted.get("processing_error"),
                )
                apply_form_data_to_record(record, extracted)
                if len(source_images) > 1:
                    record.raw_json = {**record.raw_json, "source_pdf_page": page_index}
                db.add(record)
                batch.processed_files += 1
                if extracted.get("uncertain_fields"):
                    needs_review = True
        except Exception as exc:
            batch.failed_files += 1
            if batch.processed_files == 0:
                batch.status = "FAILED"
            record = ScholarshipRecord(
                batch_id=batch.id,
                user_id=current_user.id,
                source_file_name=Path(upload.filename or f"failed_{index}.jpg").name,
                source_image_path=str(Path(settings.upload_dir) / (upload.filename or f"failed_{index}.jpg")),
                processed_image_path=None,
                raw_text=str(exc),
                raw_json={"error": str(exc)},
                uncertain_fields=["upload", "processing"],
                status="FAILED",
            )
            db.add(record)

    if batch.status != "FAILED":
        batch.status = "COMPLETED"

    db.commit()
    db.refresh(batch)
    loaded_records = db.query(ScholarshipRecord).filter(ScholarshipRecord.batch_id == batch.id).order_by(ScholarshipRecord.id.asc()).all()
    return BatchResponse(batch=BatchRead.model_validate(batch), records=[_record_to_schema(record) for record in loaded_records])


@router.get("", response_model=list[BatchRead])
def list_batches(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    batches = db.query(UploadBatch).filter(UploadBatch.user_id == current_user.id).order_by(UploadBatch.created_at.desc()).all()
    return batches


@router.get("/{batch_id}", response_model=BatchResponse)
def get_batch(batch_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    batch = db.query(UploadBatch).filter(UploadBatch.id == batch_id, UploadBatch.user_id == current_user.id).first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    records = db.query(ScholarshipRecord).filter(ScholarshipRecord.batch_id == batch_id).order_by(ScholarshipRecord.id.asc()).all()
    return BatchResponse(batch=BatchRead.model_validate(batch), records=[_record_to_schema(record) for record in records])
