from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError as YtDlpDownloadError

from .exceptions import DownloadError
from .history import HistoryStore
from .utils import ensure_ffmpeg_available, is_audio_file, preferred_extension, sanitize_filename


@dataclass
class DownloadResult:
    source_url: str
    final_path: Path
    title: str
    uploader: str
    extractor: str
    media_id: str
    format: str
    skipped: bool = False


class AudioDownloader:
    def __init__(self, downloads_dir: Path, history: HistoryStore) -> None:
        self.downloads_dir = downloads_dir
        self.downloads_dir.mkdir(parents=True, exist_ok=True)
        self.history = history

    def download_many(
        self,
        urls: Iterable[str],
        *,
        fmt: str,
        allow_playlist: bool,
        show_info_only: bool,
        skip_history: bool,
    ) -> list[DownloadResult]:
        results: list[DownloadResult] = []
        for url in urls:
            url = url.strip()
            if not url:
                continue
            results.extend(
                self.download(
                    url,
                    fmt=fmt,
                    allow_playlist=allow_playlist,
                    show_info_only=show_info_only,
                    skip_history=skip_history,
                )
            )
        return results

    def download(
        self,
        url: str,
        *,
        fmt: str,
        allow_playlist: bool,
        show_info_only: bool,
        skip_history: bool,
    ) -> list[DownloadResult]:
        ensure_ffmpeg_available()
        preferred_extension(fmt)

        if not skip_history and self.history.exists(url, fmt):
            return [
                DownloadResult(
                    source_url=url,
                    final_path=Path(),
                    title="Уже есть в history.json",
                    uploader="",
                    extractor="",
                    media_id="",
                    format=fmt,
                    skipped=True,
                )
            ]

        with tempfile.TemporaryDirectory(prefix="audiodl_") as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            options = self._build_options(
                tmp_dir=tmp_dir,
                fmt=fmt,
                allow_playlist=allow_playlist,
                simulate=show_info_only,
            )

            try:
                with YoutubeDL(options) as ydl:
                    info = ydl.extract_info(url, download=not show_info_only)
            except YtDlpDownloadError as exc:
                raise DownloadError(f"Не удалось обработать ссылку: {url}\n{exc}") from exc
            except Exception as exc:  # pragma: no cover - safety net
                raise DownloadError(f"Непредвиденная ошибка при обработке ссылки: {url}\n{exc}") from exc

            if show_info_only:
                return self._build_info_results(url, info, fmt)

            entries = info.get("entries") if isinstance(info, dict) else None
            if entries:
                return self._finalize_playlist_download(
                    source_url=url,
                    entries=list(entries),
                    tmp_dir=tmp_dir,
                    fmt=fmt,
                    skip_history=skip_history,
                )

            result = self._finalize_single_download(
                source_url=url,
                info=info,
                tmp_dir=tmp_dir,
                fmt=fmt,
                skip_history=skip_history,
            )
            return [result]

    @staticmethod
    def _build_options(*, tmp_dir: Path, fmt: str, allow_playlist: bool, simulate: bool) -> dict:
        extract_audio_pp = {
            "key": "FFmpegExtractAudio",
            "preferredcodec": fmt,
        }
        if fmt == "mp3":
            extract_audio_pp["preferredquality"] = "320"

        return {
            "format": "bestaudio/best",
            "noplaylist": not allow_playlist,
            "paths": {"home": str(tmp_dir)},
            "outtmpl": {"default": "%(title).120s [%(id)s].%(ext)s"},
            "quiet": True,
            "no_warnings": True,
            "writethumbnail": True,
            "postprocessors": [
                extract_audio_pp,
                {"key": "FFmpegMetadata"},
                {"key": "EmbedThumbnail"},
            ],
            "simulate": simulate,
        }

    def _build_info_results(self, source_url: str, info: dict, fmt: str) -> list[DownloadResult]:
        entries = info.get("entries") if isinstance(info, dict) else None
        if entries:
            results: list[DownloadResult] = []
            for entry in entries:
                if entry is None:
                    continue
                results.append(
                    DownloadResult(
                        source_url=source_url,
                        final_path=Path(),
                        title=entry.get("title", "Без названия"),
                        uploader=self._extract_uploader(entry),
                        extractor=entry.get("extractor", "unknown"),
                        media_id=entry.get("id", "unknown"),
                        format=fmt,
                    )
                )
            return results

        return [
            DownloadResult(
                source_url=source_url,
                final_path=Path(),
                title=info.get("title", "Без названия"),
                uploader=self._extract_uploader(info),
                extractor=info.get("extractor", "unknown"),
                media_id=info.get("id", "unknown"),
                format=fmt,
            )
        ]

    def _finalize_playlist_download(
        self,
        *,
        source_url: str,
        entries: list[dict],
        tmp_dir: Path,
        fmt: str,
        skip_history: bool,
    ) -> list[DownloadResult]:
        audio_files = [path for path in tmp_dir.rglob("*") if is_audio_file(path)]
        results: list[DownloadResult] = []

        for entry in (entry for entry in entries if entry is not None):
            audio_path = self._find_audio_for_entry(audio_files, entry)
            if audio_path is None:
                raise DownloadError(
                    f"Не найден итоговый аудиофайл для элемента плейлиста: {entry.get('title', 'Без названия')}"
                )
            final_path = self._move_to_downloads(audio_path, entry, fmt)
            results.append(self._register_result(source_url, final_path, entry, fmt, skip_history))
        return results

    def _finalize_single_download(
        self,
        *,
        source_url: str,
        info: dict,
        tmp_dir: Path,
        fmt: str,
        skip_history: bool,
    ) -> DownloadResult:
        audio_files = [path for path in tmp_dir.rglob("*") if is_audio_file(path)]
        if not audio_files:
            raise DownloadError(
                "Скачивание завершилось без итогового аудиофайла. Проверьте, установлен ли ffmpeg и доступна ли ссылка."
            )
        audio_path = self._find_audio_for_entry(audio_files, info)
        if audio_path is None:
            audio_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            audio_path = audio_files[0]
        final_path = self._move_to_downloads(audio_path, info, fmt)
        return self._register_result(source_url, final_path, info, fmt, skip_history)


    @staticmethod
    def _find_audio_for_entry(audio_files: list[Path], info: dict) -> Path | None:
        media_id = str(info.get("id", "")).strip()
        if not media_id:
            return None
        marker = f"[{media_id}]"
        for path in audio_files:
            if marker in path.stem:
                return path
        return None

    def _move_to_downloads(self, source_file: Path, info: dict, fmt: str) -> Path:
        uploader = self._extract_uploader(info)
        title = info.get("track") or info.get("title") or source_file.stem
        base_name = sanitize_filename(f"{uploader} - {title}")
        extension = f".{preferred_extension(fmt)}"
        destination = self._unique_destination(self.downloads_dir / f"{base_name}{extension}")
        source_file.replace(destination)
        return destination

    @staticmethod
    def _extract_uploader(info: dict) -> str:
        return (
            info.get("artist")
            or info.get("uploader")
            or info.get("creator")
            or info.get("channel")
            or "Unknown Artist"
        )

    @staticmethod
    def _unique_destination(path: Path) -> Path:
        if not path.exists():
            return path
        stem = path.stem
        suffix = path.suffix
        parent = path.parent
        counter = 1
        while True:
            candidate = parent / f"{stem} ({counter}){suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def _register_result(
        self,
        source_url: str,
        final_path: Path,
        info: dict,
        fmt: str,
        skip_history: bool,
    ) -> DownloadResult:
        result = DownloadResult(
            source_url=source_url,
            final_path=final_path,
            title=info.get("title", final_path.stem),
            uploader=self._extract_uploader(info),
            extractor=info.get("extractor", "unknown"),
            media_id=info.get("id", "unknown"),
            format=fmt,
        )
        if not skip_history:
            self.history.add(
                self.history.build_entry(
                    source_url=source_url,
                    fmt=fmt,
                    output_path=final_path,
                    title=result.title,
                    uploader=result.uploader,
                    extractor=result.extractor,
                    media_id=result.media_id,
                )
            )
        return result
