"""M3U / M3U8 parser supporting EXTINF attributes, headers, and multiple streams."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

ATTR_PATTERN = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


@dataclass
class ParsedEntry:
    """Represents a single parsed M3U/M3U8 stream entry."""

    name: str
    url: str
    tvg_id: str = ""
    tvg_name: str = ""
    tvg_logo: str = ""
    group_title: str = ""
    extras: dict[str, str] = field(default_factory=dict)


def _extract_attributes(extinf_line: str) -> tuple[dict[str, str], str]:
    """Split an #EXTINF line into attributes and display name."""
    if "," in extinf_line:
        meta_part, display_name = extinf_line.split(",", 1)
    else:
        meta_part, display_name = extinf_line, ""

    attrs: dict[str, str] = {}
    for match in ATTR_PATTERN.finditer(meta_part):
        attrs[match.group(1).lower()] = match.group(2).strip()

    return attrs, display_name.strip()


def parse_m3u(content: str) -> list[ParsedEntry]:
    """Parse M3U/M3U8 text into structured entries, skipping malformed blocks."""
    if not content:
        return []

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    entries: list[ParsedEntry] = []
    pending_extinf: str | None = None
    pending_extvlcopt: dict[str, str] = {}

    for line in lines:
        if line.startswith("#EXTM3U"):
            continue
        if line.startswith("#EXTINF:"):
            pending_extinf = line
            pending_extvlcopt = {}
            continue
        if line.startswith("#EXTVLCOPT:"):
            opt = line.split(":", 1)[1]
            if "=" in opt:
                k, v = opt.split("=", 1)
                pending_extvlcopt[k.strip().lower()] = v.strip()
            continue
        if line.startswith("#"):
            continue

        url = line
        if not (url.startswith("http://") or url.startswith("https://")):
            pending_extinf = None
            pending_extvlcopt = {}
            continue

        if pending_extinf is not None:
            attrs, display_name = _extract_attributes(pending_extinf)
            tvg_name = attrs.get("tvg-name", "")
            name = display_name or tvg_name or "UNKNOWN"
            entries.append(
                ParsedEntry(
                    name=name,
                    url=url,
                    tvg_id=attrs.get("tvg-id", ""),
                    tvg_name=tvg_name or name,
                    tvg_logo=attrs.get("tvg-logo", ""),
                    group_title=attrs.get("group-title", ""),
                    extras=dict(pending_extvlcopt),
                )
            )
            pending_extinf = None
            pending_extvlcopt = {}

    return entries


def entries_to_dicts(entries: list[ParsedEntry]) -> list[dict[str, Any]]:
    """Convert ParsedEntry objects to plain dictionaries."""
    return [
        {
            "name": e.name,
            "url": e.url,
            "tvg_id": e.tvg_id,
            "tvg_name": e.tvg_name,
            "tvg_logo": e.tvg_logo,
            "group_title": e.group_title,
            "extras": e.extras,
        }
        for e in entries
    ]
