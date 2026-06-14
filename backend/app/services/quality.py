from __future__ import annotations

from typing import Any

from .postprocess import CANONICAL_MAJORS, comparable, is_valid_birth_date, is_valid_vn_mobile, looks_like_email


STRUCTURED_FIELDS = {"phone", "email", "date_of_birth"}
MAJOR_FIELDS = {"interested_major", "aspiration_1", "aspiration_2", "aspiration_3"}
HIGH_RISK_FIELDS = {"student_name", *MAJOR_FIELDS}


def assess_result(data: dict[str, Any]) -> dict[str, list[str]]:
    validation_errors: set[str] = set()
    risk_fields: set[str] = set(data.get("uncertain_fields") or [])

    phone = str(data.get("phone", "") or "")
    if phone and not is_valid_vn_mobile(phone):
        validation_errors.add("phone")

    email = str(data.get("email", "") or "")
    if email and not looks_like_email(email):
        validation_errors.add("email")

    date_of_birth = str(data.get("date_of_birth", "") or "")
    if date_of_birth and not is_valid_birth_date(date_of_birth):
        validation_errors.add("date_of_birth")

    student_name = str(data.get("student_name", "") or "").strip()
    if student_name:
        parts = student_name.split()
        if len(parts) < 2 or any(any(ch.isdigit() for ch in part) for part in parts):
            validation_errors.add("student_name")
        risk_fields.add("student_name")
    else:
        risk_fields.add("student_name")

    for field in MAJOR_FIELDS:
        value = str(data.get(field, "") or "").strip()
        if not value:
            continue
        if not is_known_major(value):
            validation_errors.add(field)
        if field in {"aspiration_1", "aspiration_2", "aspiration_3"} and value:
            risk_fields.add(field)

    risk_fields.update(validation_errors)
    risk_fields.update(field for field in HIGH_RISK_FIELDS if field in data.get("uncertain_fields", []))

    return {
        "validation_errors": sorted(validation_errors),
        "risk_fields": sorted(risk_fields),
    }


def merge_with_reread(primary: dict[str, Any], reread: dict[str, Any], risk_fields: list[str]) -> dict[str, Any]:
    merged = dict(primary)
    conflicts: list[str] = []
    uncertain = set(primary.get("uncertain_fields") or [])

    for field in risk_fields:
        primary_value = str(primary.get(field, "") or "").strip()
        reread_value = str(reread.get(field, "") or "").strip()
        if not reread_value:
            uncertain.add(field)
            continue

        if not primary_value:
            merged[field] = reread_value
            continue

        if comparable(primary_value) == comparable(reread_value):
            merged[field] = reread_value
            continue

        if field in STRUCTURED_FIELDS and field_has_error(primary, field) and not field_has_error(reread, field):
            merged[field] = reread_value
            continue

        if field in MAJOR_FIELDS and is_known_major(reread_value):
            merged[field] = reread_value
            if comparable(primary_value) != comparable(reread_value):
                uncertain.add(field)
                conflicts.append(field)
            continue

        # Names are high-risk. A disagreement is useful, but should still be reviewed.
        if field == "student_name":
            merged[field] = reread_value
            uncertain.add(field)
            conflicts.append(field)
            continue

        uncertain.add(field)
        conflicts.append(field)

    merged["uncertain_fields"] = sorted(uncertain)
    if conflicts:
        merged["conflict_fields"] = sorted(set((primary.get("conflict_fields") or []) + conflicts))
    return merged


def is_known_major(value: str) -> bool:
    key = comparable(value)
    return any(comparable(major) == key for major in CANONICAL_MAJORS)


def field_has_error(data: dict[str, Any], field: str) -> bool:
    if field == "phone":
        return bool(data.get(field)) and not is_valid_vn_mobile(str(data.get(field)))
    if field == "email":
        return bool(data.get(field)) and not looks_like_email(str(data.get(field)))
    if field == "date_of_birth":
        return bool(data.get(field)) and not is_valid_birth_date(str(data.get(field)))
    if field in MAJOR_FIELDS:
        return bool(data.get(field)) and not is_known_major(str(data.get(field)))
    return False
