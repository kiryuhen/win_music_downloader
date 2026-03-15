from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .downloader import AudioDownloader
from .exceptions import AudioDlError, InputError
from .history import HistoryStore
from .utils import SUPPORTED_AUDIO_FORMATS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audiodl",
        description="Скачать аудио из YouTube и SoundCloud в MP3/WAV/FLAC через Windows Terminal.",
    )
    parser.add_argument(
        "urls",
        nargs="*",
        help="Одна или несколько ссылок на YouTube/SoundCloud.",
    )
    parser.add_argument(
        "--file",
        type=Path,
        help="TXT-файл со списком ссылок: по одной ссылке на строку.",
    )
    parser.add_argument(
        "--format",
        choices=sorted(SUPPORTED_AUDIO_FORMATS),
        default="mp3",
        help="Формат итогового аудиофайла. По умолчанию mp3.",
    )
    parser.add_argument(
        "--mp3",
        action="store_true",
        help="Быстрый флаг для выбора формата mp3.",
    )
    parser.add_argument(
        "--wav",
        action="store_true",
        help="Быстрый флаг для выбора формата wav.",
    )
    parser.add_argument(
        "--flac",
        action="store_true",
        help="Быстрый флаг для выбора формата flac.",
    )
    parser.add_argument(
        "--playlist",
        action="store_true",
        help="Разрешить скачивание плейлистов/сетов.",
    )
    parser.add_argument(
        "--info",
        action="store_true",
        help="Только показать информацию о треке/плейлисте без скачивания.",
    )
    parser.add_argument(
        "--open-folder",
        action="store_true",
        help="Показать папку, куда сохраняются файлы.",
    )
    parser.add_argument(
        "--skip-history",
        action="store_true",
        help="Не проверять и не записывать history.json для текущего запуска.",
    )
    parser.add_argument(
        "--show-history-path",
        action="store_true",
        help="Показать путь к файлу history.json и выйти.",
    )
    return parser


def resolve_format(args: argparse.Namespace) -> str:
    quick_flags = [flag for flag, enabled in (("mp3", args.mp3), ("wav", args.wav), ("flac", args.flac)) if enabled]
    if len(quick_flags) > 1:
        raise InputError("Нельзя указывать несколько быстрых флагов формата одновременно: --mp3, --wav, --flac.")
    if len(quick_flags) == 1:
        return quick_flags[0]
    return args.format


def collect_urls(args: argparse.Namespace) -> list[str]:
    urls = list(args.urls)
    if args.file:
        if not args.file.exists():
            raise InputError(f"TXT-файл не найден: {args.file}")
        file_urls = [line.strip() for line in args.file.read_text(encoding="utf-8").splitlines() if line.strip()]
        urls.extend(file_urls)

    deduplicated: list[str] = []
    seen: set[str] = set()
    for url in urls:
        normalized = url.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            deduplicated.append(normalized)
    return deduplicated


def print_results(results, show_info_only: bool) -> None:
    if not results:
        print("Нечего обрабатывать.")
        return

    for result in results:
        if result.skipped:
            print(f"[SKIP] {result.source_url} -> уже есть в истории для формата {result.format}")
            continue

        if show_info_only:
            print(f"[INFO] {result.title}")
            print(f"       uploader: {result.uploader}")
            print(f"       extractor: {result.extractor}")
            print(f"       id: {result.media_id}")
            print(f"       requested format: {result.format}")
            continue

        print(f"[OK] {result.title}")
        print(f"     artist/uploader: {result.uploader}")
        print(f"     saved to: {result.final_path}")
        print(f"     source: {result.source_url}")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    downloads_dir = Path.home() / "Downloads"
    history = HistoryStore()

    try:
        if args.open_folder:
            print(downloads_dir)
            return

        if args.show_history_path:
            print(history.history_file)
            return

        fmt = resolve_format(args)
        urls = collect_urls(args)
        if not urls:
            raise InputError("Нужно передать хотя бы одну ссылку или указать --file links.txt")

        downloader = AudioDownloader(downloads_dir=downloads_dir, history=history)
        results = downloader.download_many(
            urls,
            fmt=fmt,
            allow_playlist=args.playlist,
            show_info_only=args.info,
            skip_history=args.skip_history,
        )
        print_results(results, show_info_only=args.info)
    except AudioDlError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    except KeyboardInterrupt:
        print("Операция прервана пользователем.", file=sys.stderr)
        raise SystemExit(130)


if __name__ == "__main__":
    main()
