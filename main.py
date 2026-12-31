"""Entry point for VIPMOD_KB automated IPTV playlist generation."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from src.api_fetcher import ApiFetchError, fetch_source_playlist
from src.backup_manager import filter_working_streams
from src.category_manager import CategoryManager
from src.channel_id_manager import ChannelIdManager
from src.channel_manager import build_managed_channels
from src.m3u_parser import parse_m3u
from src.permanent_manager import MAIN_TV_STREAM, load_permanent_channels
from src.playlist_generator import write_playlists
from src.stream_checker import validate_streams_concurrent
from src.validators import validate_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("vipmod_kb")


def run_pipeline(repo_root: Path, skip_stream_check: bool = False) -> int:
    config_dir = repo_root / "config"
    settings = json.loads((config_dir / "settings.json").read_text(encoding="utf-8"))
    validate_settings(settings)

    permanent_channels = load_permanent_channels(config_dir / "permanent_channels.json")
    id_manager = ChannelIdManager(
        config_dir / "channel_ids.json",
        suffix=str(settings.get("channel_suffix", "🔰KB★")),
    )
    category_manager = CategoryManager(config_dir / "categories.json")

    try:
        raw_playlist = fetch_source_playlist(
            timeout=int(settings.get("request_timeout", 15)),
            retry_attempts=int(settings.get("retry_attempts", 2)),
        )
    except ApiFetchError as exc:
        logger.error("Source fetch failed: %s. Preserving existing playlists.", exc)
        return 1

    try:
        parsed_entries = parse_m3u(raw_playlist)
    except Exception as exc:
        logger.error("Playlist parsing failed: %s. Preserving existing playlists.", exc)
        return 1

    channels = build_managed_channels(
        parsed_entries=parsed_entries,
        permanent_channels=permanent_channels,
        id_manager=id_manager,
        category_manager=category_manager,
        suffix=str(settings.get("channel_suffix", "🔰KB★")),
    )

    all_urls = [url for ch in channels for url in ch.streams]
    if skip_stream_check:
        validity = {url: True for url in all_urls}
    else:
        validity = validate_streams_concurrent(
            all_urls,
            max_workers=int(settings.get("max_workers", 10)),
            timeout=int(settings.get("request_timeout", 15)),
            retry_attempts=1,
        )

    working_channels = []
    for ch in channels:
        valid_streams = filter_working_streams(ch.streams, validity)
        if ch.is_main_tv and MAIN_TV_STREAM not in valid_streams:
            valid_streams.insert(0, MAIN_TV_STREAM)
        if valid_streams or ch.is_main_tv:
            ch.streams = valid_streams
            working_channels.append(ch)

    if not working_channels:
        logger.error("No working channels remained. Preserving existing playlists.")
        return 1

    id_manager.save()
    summary = write_playlists(
        repo_root=repo_root,
        settings=settings,
        channels=working_channels,
        permanent_count=len(permanent_channels),
    )
    logger.info(
        "Generated playlists: %d working channels, %d category files.",
        summary["main_channels"],
        summary["category_files"],
    )
    return 0


if __name__ == "__main__":
    skip_check = "--skip-check" in sys.argv
    sys.exit(run_pipeline(Path(__file__).resolve().parent, skip_stream_check=skip_check))
