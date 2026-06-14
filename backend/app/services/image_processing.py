from pathlib import Path

import cv2
import numpy as np

from ..core.config import settings


def _deskew_and_crop(image):
    image_area = image.shape[0] * image.shape[1]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:10]
    for contour in contours:
        if cv2.contourArea(contour) < image_area * 0.35:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4:
            points = approx.reshape(4, 2)
            rect = np.zeros((4, 2), dtype="float32")
            s = points.sum(axis=1)
            rect[0] = points[np.argmin(s)]
            rect[2] = points[np.argmax(s)]
            diff = np.diff(points, axis=1)
            rect[1] = points[np.argmin(diff)]
            rect[3] = points[np.argmax(diff)]

            width_a = np.linalg.norm(rect[2] - rect[3])
            width_b = np.linalg.norm(rect[1] - rect[0])
            height_a = np.linalg.norm(rect[1] - rect[2])
            height_b = np.linalg.norm(rect[0] - rect[3])
            max_width = int(max(width_a, width_b))
            max_height = int(max(height_a, height_b))
            if max_width < 300 or max_height < 180:
                continue
            aspect_ratio = max_width / max_height if max_height else 0
            if not 0.8 <= aspect_ratio <= 3.0:
                continue

            destination = np.array(
                [[0, 0], [max_width - 1, 0], [max_width - 1, max_height - 1], [0, max_height - 1]],
                dtype="float32",
            )
            transform = cv2.getPerspectiveTransform(rect, destination)
            return cv2.warpPerspective(image, transform, (max_width, max_height))
    return image


def preprocess_image(source_path: str) -> str:
    Path(settings.processed_dir).mkdir(parents=True, exist_ok=True)
    image = cv2.imread(source_path)
    if image is None:
        return source_path

    processed = _deskew_and_crop(image)
    gray = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)

    denoised = cv2.fastNlMeansDenoising(gray, h=7)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.2)
    sharpen = cv2.addWeighted(enhanced, 1.25, blur, -0.25, 0)

    height, width = sharpen.shape
    if width < 1500:
        target_width = min(2200, 1500)
        scale = target_width / width
        sharpen = cv2.resize(sharpen, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    output_path = Path(settings.processed_dir) / (Path(source_path).stem + "_processed.jpg")
    cv2.imwrite(str(output_path), sharpen, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return str(output_path)
