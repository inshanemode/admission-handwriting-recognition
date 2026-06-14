from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any


ASPIRATION_FIELDS = {"interested_major", "aspiration_1", "aspiration_2", "aspiration_3"}
PROVINCE_FIELDS = {"province_city", "high_school_province_city"}

CANONICAL_MAJORS = [
    "Công nghệ thông tin",
    "Khoa học máy tính",
    "Trí tuệ nhân tạo",
    "Kỹ thuật phần mềm",
    "An toàn thông tin",
    "Mạng máy tính",
    "Mạng máy tính và truyền thông dữ liệu",
    "Truyền thông đa phương tiện",
    "Thiết kế đồ họa",
    "Thiết kế vi mạch bán dẫn",
    "Quản trị kinh doanh",
    "Quản trị khách sạn",
    "Marketing",
    "Tài chính - Ngân hàng",
    "Kế toán",
    "Kinh tế",
    "Luật",
    "Luật Kinh tế",
    "Du lịch",
    "Logistics",
    "Dược học",
    "Y khoa",
    "Y đa khoa",
    "Răng - Hàm - Mặt",
    "Điều dưỡng",
    "Kỹ thuật xét nghiệm y học",
    "Kỹ thuật hình ảnh y học",
    "Ngôn ngữ Anh",
    "Ngôn ngữ Trung Quốc",
    "Công nghệ thực phẩm",
    "Công nghệ kỹ thuật ô tô",
    "Công nghệ sinh học",
    "Kỹ thuật xây dựng",
    "Bất động sản",
    "Thú y",
    "Kiến trúc",
    "Quản lý đất đai",
    "Điện tử",
    "Sư phạm",
    "Sư phạm Sử",
    "Sư phạm Vật lý",
    "Sư phạm Toán",
    "Sư phạm tiểu học",
    "Sư phạm GDCD",
    "Giáo dục Chính trị",
]

MAJOR_ALIASES = {
    "cntt": "Công nghệ thông tin",
    "cnttt": "Công nghệ thông tin",
    "cntt qt": "Công nghệ thông tin",
    "cong nghe tt": "Công nghệ thông tin",
    "cong nghe ttin": "Công nghệ thông tin",
    "cong nghe thong tin": "Công nghệ thông tin",
    "cong nghe cong thong tin": "Công nghệ thông tin",
    "khmt": "Khoa học máy tính",
    "khoa hoc may tinh": "Khoa học máy tính",
    "khoa hoc my tinh": "Khoa học máy tính",
    "ai": "Trí tuệ nhân tạo",
    "ttnt": "Trí tuệ nhân tạo",
    "tri tue nhan tao": "Trí tuệ nhân tạo",
    "tri tue ntao": "Trí tuệ nhân tạo",
    "tri tue nhan tao": "Trí tuệ nhân tạo",
    "ktpm": "Kỹ thuật phần mềm",
    "ky thuat phan mem": "Kỹ thuật phần mềm",
    "ki thuat phan mem": "Kỹ thuật phần mềm",
    "attt": "An toàn thông tin",
    "an toan thong tin": "An toàn thông tin",
    "mang may tinh": "Mạng máy tính",
    "mang may tinh va truyen thong du lieu": "Mạng máy tính và truyền thông dữ liệu",
    "truyen thong": "Truyền thông đa phương tiện",
    "truyen thong da phuong tien": "Truyền thông đa phương tiện",
    "tkdh": "Thiết kế đồ họa",
    "thiet ke do hoa": "Thiết kế đồ họa",
    "thiet ke do hoa": "Thiết kế đồ họa",
    "thiet ke vi mach": "Thiết kế vi mạch bán dẫn",
    "thiet ke vi mach ban dan": "Thiết kế vi mạch bán dẫn",
    "qtkd": "Quản trị kinh doanh",
    "quan tri kinh doanh": "Quản trị kinh doanh",
    "quan tri khach san": "Quản trị khách sạn",
    "quan li khach san": "Quản trị khách sạn",
    "quan ly khach san": "Quản trị khách sạn",
    "luat kinh te": "Luật Kinh tế",
    "luat": "Luật",
    "du lich": "Du lịch",
    "duoc": "Dược học",
    "duoc hoc": "Dược học",
    "y duoc": "Dược học",
    "y khoa": "Y khoa",
    "y da khoa": "Y đa khoa",
    "rang h m": "Răng - Hàm - Mặt",
    "rang ham mat": "Răng - Hàm - Mặt",
    "dieu duong": "Điều dưỡng",
    "xet nghiem y hoc": "Kỹ thuật xét nghiệm y học",
    "ngon ngu anh": "Ngôn ngữ Anh",
    "nn anh": "Ngôn ngữ Anh",
    "ngon ngu trung": "Ngôn ngữ Trung Quốc",
    "ngon ngu trung quoc": "Ngôn ngữ Trung Quốc",
    "nn trung": "Ngôn ngữ Trung Quốc",
    "cong nghe thuc pham": "Công nghệ thực phẩm",
    "cn sinh hoc": "Công nghệ sinh học",
    "cong nghe sinh hoc": "Công nghệ sinh học",
    "cn o to": "Công nghệ kỹ thuật ô tô",
    "cong nghe ky thuat o to": "Công nghệ kỹ thuật ô tô",
    "ky thuat xay dung": "Kỹ thuật xây dựng",
    "thu y": "Thú y",
    "kien truc": "Kiến trúc",
    "dien tu": "Điện tử",
    "sp": "Sư phạm",
    "su pham": "Sư phạm",
    "su pham su": "Sư phạm Sử",
    "su pham vat ly": "Sư phạm Vật lý",
    "su pham toan": "Sư phạm Toán",
    "su pham toan1": "Sư phạm Toán",
    "su pham tieu hoc": "Sư phạm tiểu học",
    "su pham gdcd": "Sư phạm GDCD",
    "gd chinh tri": "Giáo dục Chính trị",
}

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

PROVINCE_ALIASES = {
    "ag": "An Giang",
    "an giang": "An Giang",
    "bl": "Bạc Liêu",
    "bac lieu": "Bạc Liêu",
    "bt": "Bến Tre",
    "ben tre": "Bến Tre",
    "cm": "Cà Mau",
    "ca mau": "Cà Mau",
    "ct": "Cần Thơ",
    "can tho": "Cần Thơ",
    "tp can tho": "Cần Thơ",
    "dong thap": "Đồng Tháp",
    "dt": "Đồng Tháp",
    "hau giang": "Hậu Giang",
    "hg": "Hậu Giang",
    "kg": "Kiên Giang",
    "kien giang": "Kiên Giang",
    "long an": "Long An",
    "la": "Long An",
    "soc trang": "Sóc Trăng",
    "st": "Sóc Trăng",
    "tien giang": "Tiền Giang",
    "tg": "Tiền Giang",
    "tra vinh": "Trà Vinh",
    "tv": "Trà Vinh",
    "vinh long": "Vĩnh Long",
    "vl": "Vĩnh Long",
}


def postprocess_form_data(data: dict[str, Any]) -> dict[str, Any]:
    result = dict(data)
    uncertain = set(result.get("uncertain_fields") or [])

    for field in [
        "phone",
        "email",
        "date_of_birth",
        "interested_major",
        "aspiration_1",
        "aspiration_2",
        "aspiration_3",
        "province_city",
        "high_school_province_city",
        "student_name",
        "high_school",
        "permanent_address",
        "ward_commune",
    ]:
        if field not in result:
            continue
        processed, valid, _score = postprocess_field(field, result.get(field, ""))
        result[field] = processed
        if processed and not valid:
            uncertain.add(field)

    existing = [field for field in result.get("uncertain_fields", []) if field in uncertain]
    result["uncertain_fields"] = existing + [field for field in uncertain if field not in existing]
    return result


def postprocess_field(field: str, value: Any) -> tuple[str, bool, float]:
    if field == "phone":
        text = clean_phone(value)
        return text, not text or is_valid_vn_mobile(text), 1.0 if is_valid_vn_mobile(text) else 0.0

    if field == "date_of_birth":
        text = clean_date(value)
        return text, not text or is_valid_birth_date(text), 1.0 if is_valid_birth_date(text) else 0.0

    if field == "email":
        text = clean_email(value)
        return text, not text or looks_like_email(text), 1.0 if looks_like_email(text) else 0.0

    if field in ASPIRATION_FIELDS:
        original = normalize_free_text(value)
        normalized, score = normalize_major(original)
        if normalized:
            return normalized, score >= 0.86, score
        return original, not original, 0.0

    if field in PROVINCE_FIELDS:
        original = normalize_free_text(value)
        normalized, score = normalize_province(original)
        if normalized:
            return normalized, score >= 0.82, score
        return original, not original, 0.0

    if field == "student_name":
        text = normalize_person_name(value)
        return text, not text or len(text.split()) >= 2, 1.0 if len(text.split()) >= 2 else 0.0

    return normalize_free_text(value), True, 1.0


def should_call_vision(field: str, raw_value: Any, ocr_confidence: float | None = None) -> bool:
    processed, valid, score = postprocess_field(field, raw_value)
    if not str(raw_value or "").strip():
        return True
    if not processed:
        return True
    if field == "phone":
        return not valid
    if field == "date_of_birth":
        return not valid
    if field == "email":
        return not valid or (ocr_confidence is not None and ocr_confidence < 0.55)
    if field in ASPIRATION_FIELDS | PROVINCE_FIELDS:
        return not valid or score < 0.82
    if ocr_confidence is not None and ocr_confidence < 0.60:
        return True
    return not valid


def normalize_major(value: str) -> tuple[str, float]:
    if not value:
        return "", 0.0
    key = comparable(value)
    if key in MAJOR_ALIASES:
        return MAJOR_ALIASES[key], 1.0

    for alias_key, canonical in MAJOR_ALIASES.items():
        if len(alias_key) >= 5 and alias_key in key:
            return canonical, 0.93

    normalized, score = closest_choice(value, CANONICAL_MAJORS)
    if normalized and score >= 0.76:
        return normalized, score
    return "", 0.0


def normalize_province(value: str) -> tuple[str, float]:
    if not value:
        return "", 0.0
    key = comparable(value)
    if key in PROVINCE_ALIASES:
        return PROVINCE_ALIASES[key], 1.0
    normalized, score = closest_choice(value, PROVINCES)
    if normalized and score >= 0.72:
        return normalized, score
    return "", 0.0


def clean_email(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = text.replace(" ", "")
    text = text.replace("＠", "@")
    text = text.replace("(a)", "@").replace("[a]", "@")
    text = text.replace("(at)", "@").replace("[at]", "@")
    text = text.replace("@gmail,com", "@gmail.com")
    text = text.replace("@gmai.com", "@gmail.com")
    text = text.replace("@gmaill.com", "@gmail.com")
    text = text.replace("@gmailcom", "@gmail.com")
    text = text.replace("@gmail.ccom", "@gmail.com")
    text = text.replace("@gmail..com", "@gmail.com")
    text = text.replace("gmailcom", "gmail.com")
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"^[.\-_:;]+|[.\-_:;]+$", "", text)
    text = text.replace("@.", "@")
    text = re.sub(r"\.(?=@)", "", text)
    text = re.sub(r"(@gmail)\.+(com)$", r"\1.\2", text)
    return text


def clean_phone(value: Any) -> str:
    text = str(value or "")
    text = text.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"}))
    digits = re.sub(r"\D+", "", text)
    if digits.startswith("84") and len(digits) == 11:
        return "0" + digits[2:]
    if len(digits) > 10 and digits.startswith("0"):
        return digits[:10]
    return digits


def clean_date(value: Any) -> str:
    text = str(value or "").strip()
    text = text.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"}))
    text = re.sub(r"[.\-\\]+", "/", text)
    text = re.sub(r"\s+", "", text)
    match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if match:
        day, month, year = match.groups()
        return f"{int(day):02d}/{int(month):02d}/{year}"
    compact = _date_from_digits(re.sub(r"\D+", "", text))
    return compact or text


def _date_from_digits(digits: str) -> str:
    candidates: list[tuple[str, str, str]] = []
    if len(digits) == 8:
        candidates.extend([(digits[:2], digits[2:4], digits[4:]), (digits[:1], digits[1:3], digits[3:])])
    elif len(digits) == 7:
        candidates.append((digits[:1], digits[1:3], digits[3:]))

    for day, month, year in candidates:
        if len(year) != 4:
            continue
        day_i = int(day)
        month_i = int(month)
        year_i = int(year)
        if 1 <= day_i <= 31 and 1 <= month_i <= 12 and 1990 <= year_i <= 2020:
            return f"{day_i:02d}/{month_i:02d}/{year_i}"
    return ""


def normalize_person_name(value: Any) -> str:
    text = normalize_free_text(value)
    if not text:
        return ""
    return " ".join(part[:1].upper() + part[1:] for part in text.split(" "))


def normalize_free_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split()).strip(" .:-")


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
    text = unicodedata.normalize("NFD", str(value).lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def looks_like_email(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", value))


def is_valid_vn_mobile(value: str) -> bool:
    return bool(re.fullmatch(r"0[0-9]{9}", value))


def is_valid_birth_date(value: str) -> bool:
    try:
        parsed = datetime.strptime(value, "%d/%m/%Y")
    except ValueError:
        return False
    return 1990 <= parsed.year <= 2020
