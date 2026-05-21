from __future__ import annotations

from pathlib import Path

from ..core.config import settings


def pdf_to_images(pdf_path: str) -> list[str]:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PDF upload needs PyMuPDF. Install backend requirements again.") from exc

    output_dir = Path(settings.upload_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    document = fitz.open(pdf_path)
    image_paths: list[str] = []
    try:
        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            output_path = output_dir / f"{Path(pdf_path).stem}_page_{page_index + 1}.jpg"
            pixmap.save(str(output_path))
            image_paths.append(str(output_path))
    finally:
        document.close()
    return image_paths
