from pathlib import Path

from fastapi import UploadFile

from ..core.config import settings


def ensure_directories() -> None:
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.processed_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.export_dir).mkdir(parents=True, exist_ok=True)


def save_upload_file(upload_file: UploadFile, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as buffer:
        for chunk in iter(lambda: upload_file.file.read(1024 * 1024), b""):
            buffer.write(chunk)


def public_media_path(path: str) -> str:
    normalized = Path(path).as_posix()
    if normalized.startswith("data/"):
        return "/media/" + normalized[len("data/"):]
    return "/media/" + normalized
