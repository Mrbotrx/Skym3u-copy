"""Main and per-category M3U8 playlist generator with atomic writes."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from src.channel_manager import ManagedChannel
from src.header_generator import generate_header
from src.validators import atomic_write_text, sanitize_attr, validate_playlist_content


def _format_channel_entries(channels: Iterable[ManagedChannel]) -> list[str]:
    lines: list[str] = []
    for ch in channels:
        if not ch.streams:
            continue
        tvg_id = sanitize_attr(ch.channel_id)
        tvg_name = sanitize_attr(ch.tvg_name)
        tvg_logo = sanitize_attr(ch.tvg_logo)
        group_title = sanitize_attr(ch.group_title)
        display_name = ch.display_name

        for stream_url in ch.streams:
            extinf = (
                f'#EXTINF:-1 tvg-id="{tvg_id}" tvg-name="{tvg_name}" '
                f'tvg-logo="{tvg_logo}" group-title="{group_title}",{display_name}'
            )
            lines.append(extinf)
            lines.append(stream_url.strip())
            lines.append("")
    return lines


def sort_channels_for_playlist(channels: Iterable[ManagedChannel]) -> list[ManagedChannel]:
    """Place MAIN TV first, then sort remaining channels by category and name."""
    main_tv = [c for c in channels if c.is_main_tv or c.channel_id == "01"]
    others = [c for c in channels if not (c.is_main_tv or c.channel_id == "01")]
    others_sorted = sorted(others, key=lambda c: (c.group_title.lower(), c.display_name.lower()))
    return main_tv + others_sorted


def render_playlist(
    settings: dict,
    channels: Iterable[ManagedChannel],
    permanent_count: int,
    playlist_label: str = "VIPMOD_KB",
) -> str:
    """Render a complete M3U8 playlist string."""
    ordered = sort_channels_for_playlist(channels)
    header = generate_header(settings, ordered, permanent_count, playlist_label=playlist_label)
    body = "\n".join(_format_channel_entries(ordered))
    return f"{header}{body}".rstrip() + "\n"


def write_playlists(
    repo_root: Path,
    settings: dict,
    channels: list[ManagedChannel],
    permanent_count: int,
) -> dict[str, int]:
    """Write root Vipmod_kb.m3u8, playlists/Vipmod_kb.m3u8, and category M3U8 files."""
    main_filename = str(settings.get("main_playlist", "Vipmod_kb.m3u8"))
    playlists_dir = repo_root / str(settings.get("playlists_dir", "playlists"))
    categories_dir = playlists_dir / "categories"
    categories_dir.mkdir(parents=True, exist_ok=True)

    main_content = render_playlist(settings, channels, permanent_count, playlist_label="VIPMOD_KB")
    if not validate_playlist_content(main_content):
        raise ValueError("Generated main playlist failed validation.")

    atomic_write_text(repo_root / main_filename, main_content)
    atomic_write_text(playlists_dir / main_filename, main_content)

    by_category: dict[str, list[ManagedChannel]] = {}
    for ch in channels:
        if not ch.streams:
            continue
        by_category.setdefault(ch.group_title or "Others", []).append(ch)

    expected_files: set[str] = set()
    for group_name, group_channels in sorted(by_category.items()):
        if not group_channels:
            continue
        filename = f"{group_name}.m3u8"
        expected_files.add(filename)
        cat_content = render_playlist(
            settings,
            group_channels,
            permanent_count=sum(1 for c in group_channels if c.is_permanent),
            playlist_label=f"VIPMOD_KB - {group_name}",
        )
        atomic_write_text(categories_dir / filename, cat_content)

    for existing in categories_dir.glob("*.m3u8"):
        if existing.name not in expected_files:
            existing.unlink()

    return {
        "main_channels": len([c for c in channels if c.streams]),
        "category_files": len(expected_files),
    }
