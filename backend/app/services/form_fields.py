from __future__ import annotations

from typing import Any
import json

from .postprocess import postprocess_form_data


FORM_FIELDS = [
    "student_name",
    "date_of_birth",
    "phone",
    "email",
    "permanent_address",
    "ward_commune",
    "province_city",
    "high_school",
    "interested_major",
    "aspiration_1",
    "aspiration_2",
    "aspiration_3",
    "note",
]

FIELD_LABELS = {
    "student_name": "Họ tên",
    "date_of_birth": "Ngày sinh",
    "phone": "Số điện thoại",
    "email": "Gmail",
    "permanent_address": "Địa chỉ thường trú",
    "ward_commune": "Phường/Xã",
    "province_city": "Tỉnh/Thành phố",
    "high_school": "Trường THPT",
    "interested_major": "Ngành quan tâm",
    "aspiration_1": "Nguyện vọng 1",
    "aspiration_2": "Nguyện vọng 2",
    "aspiration_3": "Nguyện vọng 3",
    "note": "Ghi chú",
}

LEGACY_FORM_FIELD_MAP = {
    "student_name": "student_name",
    "phone": "phone",
    "email": "email",
    "permanent_address": "address",
    "note": "note",
}

FORM_METADATA_KEYS = [
    "processing_error",
    "validation_errors",
    "risk_fields",
    "conflict_fields",
    "reread_fields",
    "source_pdf_page",
]


def empty_form_data() -> dict[str, Any]:
    return {field: "" for field in FORM_FIELDS} | {"uncertain_fields": list(FORM_FIELDS)}


def normalize_form_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    source = payload or {}
    result = empty_form_data()
    aliases = {
        "full_name": "student_name",
        "name": "student_name",
        "dob": "date_of_birth",
        "birth_date": "date_of_birth",
        "gmail": "email",
        "address": "permanent_address",
        "province": "province_city",
        "city": "province_city",
        "school": "high_school",
        "major": "interested_major",
        "wish_1": "aspiration_1",
        "wish_2": "aspiration_2",
        "wish_3": "aspiration_3",
    }

    for key, value in source.items():
        target = aliases.get(key, key)
        if target in FORM_FIELDS:
            result[target] = "" if value is None else str(value).strip()

    uncertain_fields = source.get("uncertain_fields", result["uncertain_fields"])
    if isinstance(uncertain_fields, list):
        result["uncertain_fields"] = [str(item) for item in uncertain_fields if str(item) in FORM_FIELDS]
    else:
        result["uncertain_fields"] = []

    raw_text = source.get("raw_text")
    if raw_text is not None:
        result["raw_text"] = str(raw_text)
    processed = postprocess_form_data(result)
    if "raw_text" in result:
        processed["raw_text"] = result["raw_text"]
    for metadata_key in ["processing_error", "validation_errors", "risk_fields", "conflict_fields", "reread_fields"]:
        if metadata_key in source:
            processed[metadata_key] = source[metadata_key]
    return processed


def form_data_from_record(record) -> dict[str, Any]:
    raw_json = record.raw_json
    if isinstance(raw_json, str):
        try:
            raw_json = json.loads(raw_json)
        except json.JSONDecodeError:
            raw_json = {}
    if not isinstance(raw_json, dict):
        raw_json = {}
    form_data = normalize_form_payload(raw_json)
    for form_field, record_field in LEGACY_FORM_FIELD_MAP.items():
        if not form_data[form_field]:
            form_data[form_field] = getattr(record, record_field, "") or ""
    form_data["uncertain_fields"] = record.uncertain_fields or form_data["uncertain_fields"]
    return form_data


def apply_form_data_to_record(record, form_data: dict[str, Any]) -> None:
    normalized = normalize_form_payload(form_data)
    raw_json = record.raw_json
    if isinstance(raw_json, str):
        try:
            raw_json = json.loads(raw_json)
        except json.JSONDecodeError:
            raw_json = {}
    if not isinstance(raw_json, dict):
        raw_json = {}

    record.student_name = normalized["student_name"]
    record.phone = normalized["phone"]
    record.email = normalized["email"]
    record.address = normalized["permanent_address"]
    record.note = normalized["note"]
    preserved_metadata = {key: raw_json[key] for key in FORM_METADATA_KEYS if key in raw_json}
    if "raw_text" in raw_json and "raw_text" not in normalized:
        preserved_metadata["raw_text"] = raw_json["raw_text"]
    record.raw_json = {**normalized, **preserved_metadata}
    record.uncertain_fields = normalized["uncertain_fields"]
