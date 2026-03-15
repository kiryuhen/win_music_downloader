from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class HistoryEntry:
    source_url: str
    format: str
    output_path: str
    title: str
    uploader: str
    extractor: str
    media_id: str
    downloaded_at_utc: str


class HistoryStore:
    def __init__(self, app_name: str = "audiodl") -> None:
        self.base_dir = self._resolve_base_dir(app_name)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.history_file = self.base_dir / "history.json"
        if not self.history_file.exists():
            self.history_file.write_text("[]", encoding="utf-8")

    @staticmethod
    def _resolve_base_dir(app_name: str) -> Path:
        import os

        local_app_data = os.getenv("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / app_name
        return Path.home() / f".{app_name}"

    def read(self) -> list[dict[str, Any]]:
        try:
            return json.loads(self.history_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []

    def write(self, items: list[dict[str, Any]]) -> None:
        self.history_file.write_text(
            json.dumps(items, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add(self, entry: HistoryEntry) -> None:
        items = self.read()
        items.append(asdict(entry))
        self.write(items)

    def exists(self, source_url: str, fmt: str) -> bool:
        items = self.read()
        normalized_url = source_url.strip()
        return any(
            item.get("source_url", "").strip() == normalized_url and item.get("format") == fmt
            for item in items
        )

    def build_entry(
        self,
        *,
        source_url: str,
        fmt: str,
        output_path: Path,
        title: str,
        uploader: str,
        extractor: str,
        media_id: str,
    ) -> HistoryEntry:
        return HistoryEntry(
            source_url=source_url,
            format=fmt,
            output_path=str(output_path),
            title=title,
            uploader=uploader,
            extractor=extractor,
            media_id=media_id,
            downloaded_at_utc=datetime.now(timezone.utc).isoformat(),
        )
