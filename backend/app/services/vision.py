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

logger = logging.getLogger(__name__)


def _normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return normalize_form_payload(payload)


def _build_prompt() -> str:
    schema_lines = "\n".join(f'- "{field}": {FIELD_LABELS[field]}' for field in FORM_FIELDS)
    return (
        "Bạn đang đọc phiếu đăng ký học bổng Đại học chính quy năm 2026 của Trường Đại học Nam Cần Thơ. "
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
        "QUY TẮC HỌ TÊN, RẤT QUAN TRỌNG:\n"
        "- Họ tên là transcription, KHÔNG phải classification. Chép sát nét chữ nhìn thấy, không tự thay bằng tên phổ biến.\n"
        "- Không tự sửa 'Nhật Quang' thành 'Khải Đăng', không tự sửa 'Cẩm Vân' thành tên khác.\n"
        "- Nếu có ảnh crop phóng to vùng Họ tên, hãy ưu tiên ảnh crop đó để xác nhận từng chữ.\n"
        "- Chú ý phân biệt chữ 'Quang' với 'Đăng'. Nếu nét đầu giống Q/Qu và phần cuối giống 'ang', đọc là 'Quang'.\n"
        "- Nếu không chắc một chữ trong tên, vẫn ghi phần đọc được và thêm 'student_name' vào uncertain_fields.\n"
        "- Ưu tiên giữ thứ tự chữ viết tay sau nhãn '1. Họ tên'.\n\n"
        "QUY TẮC NGÀNH/NGUYỆN VỌNG, RẤT QUAN TRỌNG:\n"
        "- Đừng đoán ngành chỉ vì gần giống một ngành trong danh sách. Chỉ chuẩn hóa khi chữ viết tay thật sự thể hiện ngành đó.\n"
        "- Nếu thấy các từ/cụm 'truyền thông', 'phương tiện', 'truyền thông và phương tiện', hãy trả về 'Truyền thông đa phương tiện'.\n"
        "- KHÔNG đổi 'truyền thông/phương tiện' thành 'Ngôn ngữ Trung Quốc'.\n"
        "- Chỉ trả 'Ngôn ngữ Trung Quốc' khi thấy rõ chữ 'ngôn ngữ Trung Quốc', 'Trung Quốc', hoặc 'tiếng Trung'.\n"
        "- Các ngành hợp lệ thường gặp: Công nghệ thông tin, Truyền thông đa phương tiện, Thiết kế đồ họa, Kỹ thuật phần mềm, "
        "Quản trị kinh doanh, Marketing, Dược học, Ngôn ngữ Anh, Ngôn ngữ Trung Quốc, Công nghệ kỹ thuật ô tô.\n\n"
        "QUY TẮC EMAIL/SĐT:\n"
        "- Với email, bỏ dấu chấm của dòng chấm in sẵn. Không thêm dấu chấm nếu không phải chữ viết tay.\n"
        "- Email thường có dạng ten@gmail.com. Dot leader không phải một phần email.\n"
        "- SĐT chỉ lấy chữ số viết tay, không lấy số thứ tự của nhãn in sẵn.\n\n"
        "Nếu field không có thì để chuỗi rỗng. Không bịa dữ liệu. "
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


def _call_external_vision_model(image_path: str, reference_image_path: str | None = None) -> dict[str, Any]:
    if settings.vision_provider.lower() == "gemini":
        return _call_gemini_vision_model(image_path, reference_image_path)

    content: list[dict[str, Any]] = [{"type": "text", "text": _build_prompt()}]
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


def _call_gemini_vision_model(image_path: str, reference_image_path: str | None = None) -> dict[str, Any]:
    api_key = settings.gemini_api_key or settings.google_api_key or settings.vision_api_key
    if not api_key:
        raise ValueError("Gemini API key is not configured")

    parts: list[dict[str, Any]] = [{"text": _build_prompt()}]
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
    payloads.extend(_focus_crops(image_path))
    return payloads


def _focus_crops(image_path: str) -> list[tuple[str, bytes, str]]:
    crops = [
        ("Ảnh crop phóng to vùng Họ tên. Ưu tiên ảnh này cho student_name.", (0.05, 0.35, 0.48, 0.46)),
        ("Ảnh crop phóng to vùng Nguyện vọng 1, 2, 3.", (0.05, 0.68, 0.62, 0.86)),
    ]
    try:
        image = Image.open(image_path).convert("RGB")
    except OSError:
        return []

    width, height = image.size
    payloads: list[tuple[str, bytes, str]] = []
    for label, ratios in crops:
        left, top, right, bottom = ratios
        crop = image.crop((int(width * left), int(height * top), int(width * right), int(height * bottom)))
        crop = crop.resize((crop.width * 3, crop.height * 3))
        buffer = BytesIO()
        crop.save(buffer, format="JPEG", quality=95)
        payloads.append((label, buffer.getvalue(), "image/jpeg"))
    return payloads


def _mime_type(path: str) -> str:
    return "image/png" if Path(path).suffix.lower() == ".png" else "image/jpeg"


def extract_scholarship_data(image_path: str, reference_image_path: str | None = None) -> dict[str, Any]:
    if settings.vision_api_key or settings.gemini_api_key or settings.google_api_key:
        try:
            return _normalize_payload(_call_external_vision_model(image_path, reference_image_path))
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
