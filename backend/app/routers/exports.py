from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models import ExportFile, ScholarshipRecord, UploadBatch
from ..routers.auth import get_current_user
from ..schemas import ExportRead
from ..services.exporter import create_excel_export
from ..services.form_fields import form_data_from_record

router = APIRouter(prefix="/api/exports", tags=["exports"])


@router.post("/batches/{batch_id}", response_model=ExportRead)
def export_batch(batch_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    batch = db.query(UploadBatch).filter(UploadBatch.id == batch_id, UploadBatch.user_id == current_user.id).first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    records = db.query(ScholarshipRecord).filter(ScholarshipRecord.batch_id == batch_id, ScholarshipRecord.user_id == current_user.id).order_by(ScholarshipRecord.id.asc()).all()
    export_path = create_excel_export(
        [
            {
                **form_data_from_record(record),
                "source_image_path": record.source_image_path,
                "status": record.status,
            }
            for record in records
        ],
        batch.batch_name,
    )
    file_name = Path(export_path).name
    export_file = ExportFile(
        user_id=current_user.id,
        batch_id=batch.id,
        file_path=export_path,
        file_name=file_name,
        total_records=len(records),
    )
    db.add(export_file)
    batch.status = "EXPORTED"
    for record in records:
        if record.status != "FAILED":
            record.status = "EXPORTED"
    db.commit()
    db.refresh(export_file)
    return ExportRead(
        id=export_file.id,
        user_id=export_file.user_id,
        batch_id=export_file.batch_id,
        file_path=export_file.file_path,
        file_name=export_file.file_name,
        total_records=export_file.total_records,
        created_at=export_file.created_at,
        download_url=f"/api/exports/{export_file.id}/download",
    )


@router.get("", response_model=list[ExportRead])
def list_exports(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    exports = db.query(ExportFile).filter(ExportFile.user_id == current_user.id).order_by(ExportFile.created_at.desc()).all()
    return [
        ExportRead(
            id=export_file.id,
            user_id=export_file.user_id,
            batch_id=export_file.batch_id,
            file_path=export_file.file_path,
            file_name=export_file.file_name,
            total_records=export_file.total_records,
            created_at=export_file.created_at,
            download_url=f"/api/exports/{export_file.id}/download",
        )
        for export_file in exports
    ]


@router.get("/{export_id}/download")
def download_export(export_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    export_file = db.query(ExportFile).filter(ExportFile.id == export_id, ExportFile.user_id == current_user.id).first()
    if not export_file:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")
    file_path = Path(export_file.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file missing")
    return FileResponse(path=file_path, filename=export_file.file_name, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
