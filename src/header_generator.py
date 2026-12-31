"""Dynamic M3U8 header generator with Bangladesh timezone statistics."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable
from zoneinfo import ZoneInfo

from src.channel_manager import ManagedChannel


def compute_statistics(
    channels: Iterable[ManagedChannel],
    permanent_count: int,
) -> dict[str, int]:
    """Compute playlist statistics dynamically without counting backups as channels."""
    channel_list = list(channels)
    unique_ids = {c.channel_id for c in channel_list if c.channel_id}
    working_channels = [c for c in channel_list if len(c.streams) > 0]
    total_streams = sum(len(c.streams) for c in working_channels)
    backup_streams = sum(c.backup_count for c in working_channels)
    categories = {c.group_title for c in working_channels if c.group_title}

    return {
        "total_channels": len(unique_ids),
        "working_channels": len(working_channels),
        "total_streams": total_streams,
        "backup_streams": backup_streams,
        "total_categories": len(categories),
        "permanent_channels": permanent_count,
    }


def generate_header(
    settings: dict,
    channels: Iterable[ManagedChannel],
    permanent_count: int,
    playlist_label: str = "VIPMOD_KB",
) -> str:
    """Build the professional VIPMOD_KB M3U header with zero source-URL leakage."""
    tz_name = str(settings.get("timezone", "Asia/Dhaka"))
    now_str = datetime.now(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M:%S")
    stats = compute_statistics(channels, permanent_count)

    lines = [
        "#EXTM3U",
        "",
        "# ============================================",
        "# VIPMOD_KB IPTV PLAYLIST",
        "# ============================================",
        f"# Developer: {settings.get('developer', 'Kallyan Biswas')}",
        f"# Facebook: {settings.get('facebook', 'www.Facebook.com/kallyan.biswas.28')}",
        f"# Telegram: {settings.get('telegram', 'https://t.me/iptvlinksm3u8')}",
        f"# Playlist: {playlist_label}",
        f"# Total Channels: {stats['total_channels']}",
        f"# Working Channels: {stats['working_channels']}",
        f"# Total Streams: {stats['total_streams']}",
        f"# Backup Streams: {stats['backup_streams']}",
        f"# Total Categories: {stats['total_categories']}",
        f"# Permanent Channels: {stats['permanent_channels']}",
        f"# Last Updated: {now_str}",
        f"# Timezone: {tz_name}",
        "# Status: AUTOMATICALLY UPDATED",
        "# ============================================",
        "",
    ]
    return "\n".join(lines)
