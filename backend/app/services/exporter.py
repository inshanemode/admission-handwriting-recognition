from pathlib import Path
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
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

HEADER_FILLS = {
    "stt": "DDEFEA",
    "student_name": "E4ECF8",
    "date_of_birth": "E4ECF8",
    "phone": "E0F0F3",
    "email": "E0F0F3",
    "permanent_address": "ECE7F6",
    "ward_commune": "ECE7F6",
    "province_city": "ECE7F6",
    "high_school": "F5E5EE",
    "interested_major": "F5E5EE",
    "aspiration_1": "F6E9DD",
    "aspiration_2": "F6E9DD",
    "aspiration_3": "F6E9DD",
    "note": "E8EAF6",
    "status": "F1E7D8",
    "source_image_name": "E7EBEF",
}

STATUS_STYLES = {
    "EXPORTED": ("EAF4EC", "3F6B4A"),
    "REVIEWED": ("EAF0F8", "385A7C"),
    "EXTRACTED": ("E6F2F1", "3F6B68"),
    "NEEDS_REVIEW": ("F7EEDC", "7A5A2A"),
    "PENDING": ("EEF1F4", "55606C"),
    "FAILED": ("F6E6E6", "7A3E3E"),
}

PREFERRED_WIDTHS = {
    "stt": 8,
    "student_name": 24,
    "date_of_birth": 14,
    "phone": 16,
    "email": 26,
    "permanent_address": 32,
    "ward_commune": 18,
    "province_city": 18,
    "high_school": 26,
    "interested_major": 24,
    "aspiration_1": 24,
    "aspiration_2": 24,
    "aspiration_3": 24,
    "note": 28,
    "status": 22,
    "source_image_name": 34,
}


def create_excel_export(records: Iterable[dict], batch_name: str) -> str:
    Path(settings.export_dir).mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Scholarship Records"
    worksheet.append([column_label for _, column_label in EXPORT_COLUMNS])

    for index, record in enumerate(records, start=1):
        source_image_path = record.get("source_image_path") or ""
        source_image_name = Path(source_image_path).name if source_image_path else ""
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

    style_export_sheet(worksheet)

    safe_batch_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in batch_name).strip("_") or "batch"
    file_name = f"{safe_batch_name}_export.xlsx"
    file_path = Path(settings.export_dir) / file_name
    workbook.save(file_path)
    return str(file_path)


def style_export_sheet(worksheet) -> None:
    grid_side = Side(style="thin", color="D9DEE7")
    grid_border = Border(left=grid_side, right=grid_side, top=grid_side, bottom=grid_side)
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    data_alignment = Alignment(vertical="top", wrap_text=True)

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.sheet_view.showGridLines = True
    worksheet.row_dimensions[1].height = 30

    for column_index, (column_key, _) in enumerate(EXPORT_COLUMNS, start=1):
        cell = worksheet.cell(row=1, column=column_index)
        cell.fill = PatternFill("solid", fgColor=HEADER_FILLS.get(column_key, "334155"))
        cell.font = Font(bold=True, color="263238")
        cell.alignment = header_alignment
        cell.border = grid_border

        column_letter = get_column_letter(column_index)
        worksheet.column_dimensions[column_letter].width = PREFERRED_WIDTHS.get(column_key, 18)

    status_column = next(index for index, (key, _) in enumerate(EXPORT_COLUMNS, start=1) if key == "status")
    for row_index in range(2, worksheet.max_row + 1):
        row_fill = PatternFill("solid", fgColor="FFFFFF" if row_index % 2 == 0 else "FAFBFD")
        worksheet.row_dimensions[row_index].height = 24
        for column_index in range(1, worksheet.max_column + 1):
            cell = worksheet.cell(row=row_index, column=column_index)
            cell.fill = row_fill
            cell.border = grid_border
            cell.alignment = data_alignment
            cell.font = Font(color="1F2933")

        status_cell = worksheet.cell(row=row_index, column=status_column)
        status = str(status_cell.value or "").upper()
        fill_color, font_color = STATUS_STYLES.get(status, ("F4F6F8", "55606C"))
        status_cell.fill = PatternFill("solid", fgColor=fill_color)
        status_cell.font = Font(bold=True, color=font_color)
        status_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
