"""Channel normalization, naming, and merging of permanent and discovered channels."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.backup_manager import deduplicate_streams
from src.category_manager import CategoryManager
from src.channel_id_manager import ChannelIdManager, normalize_channel_key
from src.m3u_parser import ParsedEntry
from src.permanent_manager import PermanentChannel
from src.validators import sanitize_channel_name


@dataclass
class ManagedChannel:
    """Normalized channel with persistent ID, category, and ordered streams."""

    channel_id: str
    base_name: str
    display_name: str
    tvg_name: str
    tvg_logo: str
    group_title: str
    streams: list[str] = field(default_factory=list)
    is_permanent: bool = False
    is_main_tv: bool = False

    @property
    def backup_count(self) -> int:
        return max(0, len(self.streams) - 1)


def apply_channel_suffix(name: str, suffix: str = "🔰KB★") -> tuple[str, str]:
    """Normalize base channel name and append suffix exactly once."""
    cleaned = sanitize_channel_name(name)
    if suffix:
        cleaned = re.sub(rf"(?:\s*{re.escape(suffix)})+\s*$", "", cleaned).strip()
    cleaned = re.sub(r"[🔰★]+$", "", cleaned).strip() or "UNKNOWN"
    display_name = f"{cleaned} {suffix}".strip() if suffix else cleaned
    return cleaned, display_name


def build_managed_channels(
    parsed_entries: list[ParsedEntry],
    permanent_channels: list[PermanentChannel],
    id_manager: ChannelIdManager,
    category_manager: CategoryManager,
    suffix: str = "🔰KB★",
) -> list[ManagedChannel]:
    """Group parsed entries by canonical channel identity and merge permanent channels."""
    grouped_streams: dict[str, list[str]] = {}
    grouped_meta: dict[str, ParsedEntry] = {}

    for entry in parsed_entries:
        key = normalize_channel_key(entry.tvg_name or entry.name, suffix)
        if key == "MAIN TV":
            continue
        grouped_streams.setdefault(key, []).append(entry.url)
        if key not in grouped_meta:
            grouped_meta[key] = entry

    permanent_by_key: dict[str, PermanentChannel] = {}
    managed_by_id: dict[str, ManagedChannel] = {}

    for perm in permanent_channels:
        is_main = perm.id == "01" or perm.name.upper() == "MAIN TV"
        key = "MAIN TV" if is_main else normalize_channel_key(perm.name, suffix)
        permanent_by_key[key] = perm

        ch_id = "01" if is_main else id_manager.get_or_assign_id(perm.name, preferred_id=perm.id)
        base_name, display_name = apply_channel_suffix(perm.name, suffix)
        group = category_manager.detect_group(
            base_name,
            existing_group=perm.group,
            is_permanent_main=is_main,
        )
        merged_streams = deduplicate_streams(list(perm.streams) + grouped_streams.get(key, []))
        managed_by_id[ch_id] = ManagedChannel(
            channel_id=ch_id,
            base_name=base_name,
            display_name=display_name,
            tvg_name=base_name,
            tvg_logo=perm.logo,
            group_title=group,
            streams=merged_streams,
            is_permanent=True,
            is_main_tv=is_main,
        )

    for key, entry in grouped_meta.items():
        if key in permanent_by_key:
            continue
        ch_id = id_manager.get_or_assign_id(entry.tvg_name or entry.name, preferred_id=entry.tvg_id)
        base_name, display_name = apply_channel_suffix(entry.tvg_name or entry.name, suffix)
        group = category_manager.detect_group(base_name, existing_group=entry.group_title)
        streams = deduplicate_streams(grouped_streams.get(key, []))

        if ch_id in managed_by_id:
            managed_by_id[ch_id].streams = deduplicate_streams(
                managed_by_id[ch_id].streams + streams
            )
        else:
            managed_by_id[ch_id] = ManagedChannel(
                channel_id=ch_id,
                base_name=base_name,
                display_name=display_name,
                tvg_name=base_name,
                tvg_logo=entry.tvg_logo,
                group_title=group,
                streams=streams,
                is_permanent=False,
                is_main_tv=False,
            )

    return list(managed_by_id.values())
