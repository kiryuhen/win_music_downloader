from __future__ import annotations

import re
import shutil
from pathlib import Path

from .exceptions import DependencyError

SUPPORTED_AUDIO_FORMATS = {"mp3", "wav", "flac"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"}


def ensure_ffmpeg_available() -> None:
    if shutil.which("ffmpeg") is None:
        raise DependencyError(
            "ffmpeg не найден в PATH. Установите ffmpeg для Windows и добавьте его в PATH, затем перезапустите Terminal."
        )


def sanitize_filename(name: str, max_length: int = 180) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "audio"
    return cleaned[:max_length].rstrip(" .")


def preferred_extension(fmt: str) -> str:
    if fmt not in SUPPORTED_AUDIO_FORMATS:
        raise ValueError(f"Unsupported format: {fmt}")
    return fmt


def is_audio_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS
