"""Permanent channel configuration loader and MAIN TV enforcer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAIN_TV_LOGO = (
    "https://raw.githubusercontent.com/Mrbotrx/Mrbotrx/refs/heads/main/IPTV_LINKS_LOGO.jpg"
)
MAIN_TV_STREAM = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/refs/heads/main/IPTV_LINKS_VIDEO.mp4"
)


@dataclass
class PermanentChannel:
    """Represents a manually configured permanent channel."""

    id: str
    name: str
    logo: str
    group: str
    streams: list[str] = field(default_factory=list)
    permanent: bool = True


def load_permanent_channels(path: Path) -> list[PermanentChannel]:
    """Load permanent channels and guarantee MAIN TV is present with ID 01."""
    channels: list[PermanentChannel] = []
    if path.exists():
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        for raw in data.get("channels", []):
            name = str(raw.get("name", "")).strip() or "UNKNOWN"
            ch_id = str(raw.get("id", "")).strip()
            is_main = name.upper() == "MAIN TV" or ch_id == "01"
            streams = [
                str(s).strip()
                for s in dict.fromkeys(raw.get("streams", []))
                if str(s).strip()
            ]
            if is_main:
                ch_id = "01"
                name = "MAIN TV"
                group = "Pro"
                logo = str(raw.get("logo", "")).strip() or MAIN_TV_LOGO
                if MAIN_TV_STREAM not in streams:
                    streams.insert(0, MAIN_TV_STREAM)
            else:
                if ch_id == "01":
                    ch_id = ""
                group = str(raw.get("group", "Others")).strip() or "Others"
                logo = str(raw.get("logo", "")).strip()

            channels.append(
                PermanentChannel(
                    id=ch_id,
                    name=name,
                    logo=logo,
                    group=group,
                    streams=streams,
                    permanent=True,
                )
            )

    if not any(c.id == "01" or c.name.upper() == "MAIN TV" for c in channels):
        channels.insert(
            0,
            PermanentChannel(
                id="01",
                name="MAIN TV",
                logo=MAIN_TV_LOGO,
                group="Pro",
                streams=[MAIN_TV_STREAM],
                permanent=True,
            ),
        )

    return channels
