from pathlib import Path
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from ..core.config import settings


EXPORT_COLUMNS = [
    ("stt", "STT"),
    ("student_name", "Họ tên"),
    ("date_of_birth", "Ngày sinh"),
    ("phone", "Số điện thoại"),
    ("email", "Gmail"),
    ("permanent_address", "Địa chỉ thường trú"),
    ("ward_commune", "Phường/Xã"),
    ("province_city", "Tỉnh/Thành phố"),
    ("high_school", "Trường THPT"),
    ("interested_major", "Ngành quan tâm"),
    ("aspiration_1", "Nguyện vọng 1"),
    ("aspiration_2", "Nguyện vọng 2"),
    ("aspiration_3", "Nguyện vọng 3"),
    ("note", "Ghi chú"),
    ("status", "Trạng thái kiểm tra"),
    ("source_image_name", "Tên ảnh nguồn"),
]


def create_excel_export(records: Iterable[dict], batch_name: str) -> str:
    Path(settings.export_dir).mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Scholarship Records"
    worksheet.append([column_label for _, column_label in EXPORT_COLUMNS])

    for cell in worksheet[1]:
        cell.font = Font(bold=True)

    for index, record in enumerate(records, start=1):
        source_image_name = Path(record["source_image_path"]).name
        row = {
            "stt": index,
            "student_name": record.get("student_name", ""),
            "date_of_birth": record.get("date_of_birth", ""),
            "phone": record.get("phone", ""),
            "email": record.get("email", ""),
            "permanent_address": record.get("permanent_address", ""),
            "ward_commune": record.get("ward_commune", ""),
            "province_city": record.get("province_city", ""),
            "high_school": record.get("high_school", ""),
            "interested_major": record.get("interested_major", ""),
            "aspiration_1": record.get("aspiration_1", ""),
            "aspiration_2": record.get("aspiration_2", ""),
            "aspiration_3": record.get("aspiration_3", ""),
            "note": record.get("note", ""),
            "status": record.get("status", ""),
            "source_image_name": source_image_name,
        }
        worksheet.append([row[key] for key, _ in EXPORT_COLUMNS])

    for column_index, (_, column_label) in enumerate(EXPORT_COLUMNS, start=1):
        width = max(14, min(34, len(column_label) + 4))
        worksheet.column_dimensions[get_column_letter(column_index)].width = width

    safe_batch_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in batch_name).strip("_") or "batch"
    file_name = f"{safe_batch_name}_export.xlsx"
    file_path = Path(settings.export_dir) / file_name
    workbook.save(file_path)
    return str(file_path)
