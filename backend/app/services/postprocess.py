from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any


CANONICAL_MAJORS = [
    "Công nghệ thông tin",
    "Truyền thông đa phương tiện",
    "Thiết kế đồ họa",
    "Kỹ thuật phần mềm",
    "Quản trị kinh doanh",
    "Marketing",
    "Tài chính - Ngân hàng",
    "Kế toán",
    "Luật",
    "Dược học",
    "Y khoa",
    "Răng - Hàm - Mặt",
    "Điều dưỡng",
    "Kỹ thuật xét nghiệm y học",
    "Kỹ thuật hình ảnh y học",
    "Ngôn ngữ Anh",
    "Ngôn ngữ Trung Quốc",
    "Du lịch",
    "Công nghệ thực phẩm",
    "Công nghệ kỹ thuật ô tô",
    "Kỹ thuật xây dựng",
    "Bất động sản",
    "Thú y",
    "Kiến trúc",
    "Quản lý đất đai",
]

PROVINCES = [
    "An Giang",
    "Bạc Liêu",
    "Bến Tre",
    "Cà Mau",
    "Cần Thơ",
    "Đồng Tháp",
    "Hậu Giang",
    "Kiên Giang",
    "Long An",
    "Sóc Trăng",
    "Tiền Giang",
    "Trà Vinh",
    "Vĩnh Long",
]


def postprocess_form_data(data: dict[str, Any]) -> dict[str, Any]:
    result = dict(data)
    uncertain = set(result.get("uncertain_fields") or [])

    result["phone"] = clean_phone(result.get("phone", ""))
    result["email"] = clean_email(result.get("email", ""))
    if result.get("email") and not looks_like_email(result["email"]):
        uncertain.add("email")

    for field in ["interested_major", "aspiration_1", "aspiration_2", "aspiration_3"]:
        original = str(result.get(field, "") or "").strip()
        normalized, score = normalize_major(original)
        if normalized:
            result[field] = normalized
            if score < 0.9:
                uncertain.add(field)
        elif original:
            result[field] = original
            uncertain.add(field)

    province = str(result.get("province_city", "") or "").strip()
    normalized_province, province_score = closest_choice(province, PROVINCES)
    if normalized_province and province_score >= 0.7:
        result["province_city"] = normalized_province
        if province_score < 0.9:
            uncertain.add("province_city")

    result["student_name"] = normalize_person_name(result.get("student_name", ""))
    result["date_of_birth"] = clean_date(result.get("date_of_birth", ""))
    result["uncertain_fields"] = [field for field in result.get("uncertain_fields", []) if field in uncertain] + [
        field for field in uncertain if field not in result.get("uncertain_fields", [])
    ]
    return result


def normalize_major(value: str) -> tuple[str, float]:
    if not value:
        return "", 0.0
    key = comparable(value)

    if "truyen thong" in key or "phuong tien" in key:
        return "Truyền thông đa phương tiện", 0.96

    if ("trung quoc" in key or "tieng trung" in key or "ngon ngu trung" in key) and "truyen thong" not in key:
        return "Ngôn ngữ Trung Quốc", 0.95

    normalized, score = closest_choice(value, CANONICAL_MAJORS)
    if normalized and score >= 0.74:
        return normalized, score
    return "", 0.0


def clean_email(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace(" ", "")
    text = text.replace("＠", "@")
    text = text.replace("(a)", "@").replace("[a]", "@")
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"^[.\-_:;]+|[.\-_:;]+$", "", text)
    text = text.replace("@.", "@")
    text = re.sub(r"\.(?=@)", "", text)
    text = text.replace("@gmail,com", "@gmail.com")
    text = text.replace("@gmai.com", "@gmail.com")
    text = text.replace("@gmailcom", "@gmail.com")
    text = text.replace("@gmail.ccom", "@gmail.com")
    text = text.replace("@gmail..com", "@gmail.com")
    text = re.sub(r"(@gmail)\.+(com)$", r"\1.\2", text)
    return text


def clean_phone(value: Any) -> str:
    text = str(value or "")
    text = text.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"}))
    digits = re.sub(r"\D+", "", text)
    if digits.startswith("84") and len(digits) == 11:
        return "0" + digits[2:]
    return digits


def clean_date(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"[.\-\\]+", "/", text)
    text = re.sub(r"\s+", "", text)
    match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if not match:
        return text
    day, month, year = match.groups()
    return f"{int(day):02d}/{int(month):02d}/{year}"


def normalize_person_name(value: Any) -> str:
    text = " ".join(str(value or "").strip().split())
    if not text:
        return ""
    return " ".join(part[:1].upper() + part[1:] for part in text.split(" "))


def closest_choice(value: str, choices: list[str]) -> tuple[str, float]:
    if not value:
        return "", 0.0
    value_key = comparable(value)
    best_choice = ""
    best_score = 0.0
    for choice in choices:
        choice_key = comparable(choice)
        score = SequenceMatcher(None, value_key, choice_key).ratio()
        if value_key in choice_key or choice_key in value_key:
            score = max(score, 0.86)
        if score > best_score:
            best_choice = choice
            best_score = score
    return best_choice, best_score


def comparable(value: str) -> str:
    text = unicodedata.normalize("NFD", value.lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def looks_like_email(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", value))
