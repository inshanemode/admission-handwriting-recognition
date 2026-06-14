from __future__ import annotations

import base64
import json
import logging
import re
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from ..core.config import settings
from .form_fields import FIELD_LABELS, FORM_FIELDS, empty_form_data, normalize_form_payload
from .quality import assess_result, merge_with_reread

logger = logging.getLogger(__name__)


def _normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return normalize_form_payload(payload)


def _build_prompt(reread_fields: list[str] | None = None) -> str:
    schema_lines = "\n".join(f'- "{field}": {FIELD_LABELS[field]}' for field in FORM_FIELDS)
    reread_instruction = ""
    if reread_fields:
        field_list = ", ".join(reread_fields)
        reread_instruction = (
            "\n\nCHẾ ĐỘ ĐỌC LẠI FIELD RỦI RO:\n"
            f"- Chỉ tập trung xác minh các field này: {field_list}.\n"
            "- Vẫn trả đủ JSON schema, nhưng các field ngoài danh sách nếu không chắc thì có thể để chuỗi rỗng.\n"
            "- Với field trong danh sách, hãy đọc từ CONTACT SHEET/crop tương ứng trước, rồi đối chiếu ảnh toàn phiếu.\n"
            "- Nếu khác kết quả lần trước, ưu tiên nội dung nhìn thấy trên crop, không ưu tiên tên/ngành phổ biến.\n"
        )
    return (
        "Bạn đang đọc phiếu đăng ký tuyển sinh. "
        "Đây là form cố định, có dòng chấm dot leader và chữ viết tay có thể lệch cao/thấp hơn dòng. "
        "Hãy đọc theo NHÃN IN SẴN gần nhất, không đọc theo dòng chấm một cách máy móc.\n\n"
        "QUY TẮC VỊ TRÍ FIELD:\n"
        "- Họ tên nằm sau nhãn '1. Họ tên' ở nửa trái dòng đầu phần A.\n"
        "- Ngày sinh nằm sau nhãn '2. Ngày, tháng và năm sinh' ở nửa phải cùng dòng.\n"
        "- SĐT nằm sau nhãn '3. SĐT'. Gmail nằm sau nhãn '4. Gmail'.\n"
        "- Địa chỉ thường trú nằm sau nhãn '5. Địa chỉ thường trú: Số nhà, đường'.\n"
        "- Phường/Xã nằm bên phải cùng dòng địa chỉ, sau nhãn 'Phường/Xã'.\n"
        "- Tỉnh/Thành phố của địa chỉ nằm ở dòng ngay dưới địa chỉ, sau nhãn 'Tỉnh/Thành phố'.\n"
        "- Trường THPT nằm sau nhãn '6. Trường THPT'. Tỉnh/Thành phố bên phải dòng này KHÔNG phải nguyện vọng.\n"
        "- 'Ngành đăng quan tâm' thường để trống; đừng kéo chữ của Nguyện vọng 1 lên field này.\n"
        "- Nguyện vọng 1, 2, 3 nằm ở ba dòng cuối phần B, sau đúng nhãn tương ứng.\n\n"
        "QUY TẮC GHI CHÚ:\n"
        "- Form này thường KHÔNG có vùng ghi chú riêng. Field note hầu như phải để chuỗi rỗng.\n"
        "- Tuyệt đối không copy Nguyện vọng 1/2/3 vào note.\n"
        "- Nếu thấy chữ ở dòng 'Nguyện vọng 3:' thì đó là aspiration_3, không phải note.\n\n"
        "QUY TẮC HỌ TÊN, RẤT QUAN TRỌNG:\n"
        "- Họ tên là transcription, KHÔNG phải classification. Chép sát nét chữ nhìn thấy, không tự thay bằng tên phổ biến.\n"
        "- Không tự sửa 'Nhật Quang' thành 'Khải Đăng', không tự sửa 'Cẩm Vân' thành tên khác.\n"
        "- Nếu có ảnh crop phóng to vùng Họ tên, hãy ưu tiên ảnh crop đó để xác nhận từng chữ.\n"
        "- Nếu có ảnh CONTACT SHEET, dùng đúng ô có nhãn tương ứng: NAME_DOB, PHONE_EMAIL, ADDRESS, SCHOOL, ASPIRATIONS.\n"
        "- Chú ý phân biệt chữ 'Quang' với 'Đăng'. Nếu nét đầu giống Q/Qu và phần cuối giống 'ang', đọc là 'Quang'.\n"
        "- Nếu không chắc một chữ trong tên, vẫn ghi phần đọc được và thêm 'student_name' vào uncertain_fields.\n"
        "- Ưu tiên giữ thứ tự chữ viết tay sau nhãn '1. Họ tên'.\n\n"
        "QUY TẮC NGÀNH/NGUYỆN VỌNG, RẤT QUAN TRỌNG:\n"
        "- Đừng đoán ngành chỉ vì gần giống một ngành trong danh sách. Chỉ chuẩn hóa khi chữ viết tay thật sự thể hiện ngành đó.\n"
        "- Đọc riêng từng dòng nguyện vọng. Không suy diễn Nguyện vọng 3 từ Nguyện vọng 1 hoặc 2.\n"
        "- Nếu dòng Nguyện vọng 3 có chữ giống 'thiết kế đồ họa', trả về 'Thiết kế đồ họa'.\n"
        "- Nếu thấy các từ/cụm 'truyền thông', 'phương tiện', 'truyền thông và phương tiện', hãy trả về 'Truyền thông đa phương tiện'.\n"
        "- KHÔNG đổi 'truyền thông/phương tiện' thành 'Ngôn ngữ Trung Quốc'.\n"
        "- Chỉ trả 'Ngôn ngữ Trung Quốc' khi thấy rõ chữ 'ngôn ngữ Trung Quốc', 'Trung Quốc', hoặc 'tiếng Trung'.\n"
        "- Các ngành hợp lệ thường gặp: Công nghệ thông tin, Truyền thông đa phương tiện, Thiết kế đồ họa, Kỹ thuật phần mềm, "
        "Quản trị kinh doanh, Marketing, Dược học, Ngôn ngữ Anh, Ngôn ngữ Trung Quốc, Công nghệ kỹ thuật ô tô.\n\n"
        "QUY TẮC EMAIL/SĐT:\n"
        "- Với email, bỏ dấu chấm của dòng chấm in sẵn. Không thêm dấu chấm nếu không phải chữ viết tay.\n"
        "- Email thường có dạng ten@gmail.com. Dot leader không phải một phần email.\n"
        "- SĐT chỉ lấy chữ số viết tay, không lấy số thứ tự của nhãn in sẵn.\n\n"
        "QUY TẮC NGÀY SINH:\n"
        "- Ngày sinh nằm trong ô/đường chấm bên phải dòng Họ tên, thường dạng dd/mm/yyyy.\n"
        "- Không lấy số thứ tự nhãn in sẵn làm ngày sinh.\n\n"
        "Nếu field không có thì để chuỗi rỗng. Không bịa dữ liệu. "
        f"{reread_instruction}"
        "Chỉ trả về JSON hợp lệ, không markdown, không giải thích.\n"
        "Schema JSON bắt buộc:\n"
        f"{schema_lines}\n"
        '- "uncertain_fields": mảng tên field không chắc chắn'
    )


def _extract_json(content: str) -> dict[str, Any]:
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?", "", content, flags=re.IGNORECASE).strip()
        content = re.sub(r"```$", "", content).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _call_external_vision_model(
    image_path: str,
    reference_image_path: str | None = None,
    reread_fields: list[str] | None = None,
) -> dict[str, Any]:
    if settings.vision_provider.lower() == "gemini":
        return _call_gemini_vision_model(image_path, reference_image_path, reread_fields)

    content: list[dict[str, Any]] = [{"type": "text", "text": _build_prompt(reread_fields)}]
    for label, image_bytes, mime_type in _image_payloads(image_path, reference_image_path):
        encoded_image = base64.b64encode(image_bytes).decode("utf-8")
        content.append({"type": "text", "text": label})
        content.append({"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded_image}"}})

    payload = {
        "model": settings.vision_model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
    }
    base_url = settings.vision_api_base_url.strip() or "https://api.openai.com"
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.vision_api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    data = _open_json_with_retries(request)
    content_payload = data["choices"][0]["message"]["content"]
    if isinstance(content_payload, str):
        return _extract_json(content_payload)
    return content_payload


def _call_gemini_vision_model(
    image_path: str,
    reference_image_path: str | None = None,
    reread_fields: list[str] | None = None,
) -> dict[str, Any]:
    api_key = settings.gemini_api_key or settings.google_api_key or settings.vision_api_key
    if not api_key:
        raise ValueError("Gemini API key is not configured")

    parts: list[dict[str, Any]] = [{"text": _build_prompt(reread_fields)}]
    for label, image_bytes, mime_type in _image_payloads(image_path, reference_image_path):
        encoded_image = base64.b64encode(image_bytes).decode("utf-8")
        parts.append({"text": label})
        parts.append({"inline_data": {"mime_type": mime_type, "data": encoded_image}})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0,
            "response_mime_type": "application/json",
        },
    }
    model = settings.vision_model or "gemini-2.5-flash"
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    data = _open_json_with_retries(request)
    content = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json(content)


def _open_json_with_retries(request: urllib.request.Request, attempts: int = 3) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code not in {429, 500, 502, 503, 504} or attempt == attempts - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
        except urllib.error.URLError as exc:
            last_error = exc
            if attempt == attempts - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise last_error or RuntimeError("Vision request failed")


def _image_payloads(image_path: str, reference_image_path: str | None = None) -> list[tuple[str, bytes, str]]:
    payloads: list[tuple[str, bytes, str]] = []
    payloads.append(("Ảnh toàn phiếu gốc. Dùng ảnh này để hiểu bố cục form.", Path(image_path).read_bytes(), _mime_type(image_path)))
    contact_sheet = _focus_contact_sheet(image_path)
    if contact_sheet:
        payloads.append(contact_sheet)
    return payloads


def _focus_contact_sheet(image_path: str) -> tuple[str, bytes, str] | None:
    crops = [
        ("NAME_DOB: Họ tên bên trái, ngày sinh bên phải", (0.05, 0.35, 0.95, 0.46)),
        ("PHONE_EMAIL: SĐT bên trái, Gmail bên phải", (0.05, 0.43, 0.95, 0.55)),
        ("ADDRESS: Địa chỉ thường trú, phường/xã, tỉnh/thành phố", (0.05, 0.49, 0.95, 0.63)),
        ("SCHOOL: Trường THPT và tỉnh/thành phố bên phải", (0.05, 0.57, 0.95, 0.69)),
        ("ASPIRATIONS: Nguyện vọng 1, 2, 3", (0.05, 0.68, 0.70, 0.88)),
    ]
    try:
        image = Image.open(image_path).convert("RGB")
    except OSError:
        return None

    width, height = image.size
    rendered_rows: list[Image.Image] = []
    for label, ratios in crops:
        left, top, right, bottom = ratios
        crop = image.crop((int(width * left), int(height * top), int(width * right), int(height * bottom)))
        crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.BICUBIC)
        label_bar = Image.new("RGB", (crop.width, 34), "white")
        try:
            from PIL import ImageDraw

            draw = ImageDraw.Draw(label_bar)
            draw.text((8, 9), label, fill="black")
        except Exception:
            pass
        row = Image.new("RGB", (crop.width, crop.height + label_bar.height), "white")
        row.paste(label_bar, (0, 0))
        row.paste(crop, (0, label_bar.height))
        rendered_rows.append(row)

    sheet_width = max(row.width for row in rendered_rows)
    sheet_height = sum(row.height for row in rendered_rows) + 16 * (len(rendered_rows) - 1)
    sheet = Image.new("RGB", (sheet_width, sheet_height), "white")
    y = 0
    for row in rendered_rows:
        sheet.paste(row, (0, y))
        y += row.height + 16

    buffer = BytesIO()
    sheet.save(buffer, format="JPEG", quality=92)
    return ("CONTACT SHEET phóng to các vùng field. Đọc theo nhãn trên từng ô crop.", buffer.getvalue(), "image/jpeg")


def _mime_type(path: str) -> str:
    return "image/png" if Path(path).suffix.lower() == ".png" else "image/jpeg"


def extract_scholarship_data(image_path: str, reference_image_path: str | None = None) -> dict[str, Any]:
    if settings.vision_api_key or settings.gemini_api_key or settings.google_api_key:
        try:
            primary = _normalize_payload(_call_external_vision_model(image_path, reference_image_path))
            quality = assess_result(primary)
            primary.update(quality)
            primary["uncertain_fields"] = _merge_field_lists(primary.get("uncertain_fields", []), quality["validation_errors"], quality["risk_fields"])

            reread_fields = _fields_for_reread(quality["risk_fields"])
            if reread_fields:
                try:
                    reread = _normalize_payload(_call_external_vision_model(image_path, reference_image_path, reread_fields))
                    merged = _normalize_payload(merge_with_reread(primary, reread, reread_fields))
                    merged_quality = assess_result(merged)
                    merged.update(merged_quality)
                    merged["uncertain_fields"] = _merge_field_lists(
                        merged.get("uncertain_fields", []),
                        merged_quality["validation_errors"],
                        merged_quality["risk_fields"],
                        merged.get("conflict_fields", []),
                    )
                    merged["reread_fields"] = reread_fields
                    return merged
                except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, KeyError, ValueError) as exc:
                    logger.exception("Risk-field reread failed")
                    primary["processing_error"] = f"Risk-field reread failed: {exc}"
                    return primary
            return primary
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, KeyError, ValueError) as exc:
            logger.exception("Vision extraction failed")
            fallback = empty_form_data()
            fallback["raw_text"] = f"Vision extraction failed: {exc}"
            fallback["processing_error"] = str(exc)
            return fallback

    fallback = empty_form_data()
    fallback["raw_text"] = "Vision LLM is not configured. Review required."
    fallback["uncertain_fields"] = list(FORM_FIELDS)
    stem = Path(image_path).stem.replace("_processed", "")
    if stem:
        fallback["note"] = f"File: {stem}"
    return fallback


def _fields_for_reread(risk_fields: list[str]) -> list[str]:
    if not settings.vision_reread_enabled:
        return []
    priority = ["student_name", "aspiration_1", "aspiration_2", "aspiration_3", "date_of_birth", "phone", "email"]
    selected = [field for field in priority if field in risk_fields]
    return selected[: max(1, settings.vision_reread_max_fields)]


def _merge_field_lists(*field_lists: list[str]) -> list[str]:
    merged: list[str] = []
    for field_list in field_lists:
        for field in field_list or []:
            if field not in merged:
                merged.append(field)
    return merged
