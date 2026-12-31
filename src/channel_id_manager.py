"""Persistent channel ID allocator supporting IDs beyond 99 without collisions."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.validators import atomic_write_text


def normalize_channel_key(name: str, suffix: str = "🔰KB★") -> str:
    """Create a canonical uppercase mapping key for a channel."""
    key = name.upper()
    if suffix:
        key = key.replace(suffix.upper(), " ")
    key = re.sub(r"[🔰★]+", " ", key)
    key = re.sub(r"[^A-Z0-9]+", " ", key)
    key = re.sub(r"\s+", " ", key).strip()
    return key or "UNKNOWN"


def format_channel_id(num: int) -> str:
    """Format numeric IDs with zero-padding (01..99, 100+, no collisions)."""
    return f"{num:02d}"


class ChannelIdManager:
    """Manages persistent tvg-id assignments across GitHub Actions runs."""

    def __init__(self, path: Path, suffix: str = "🔰KB★") -> None:
        self.path = path
        self.suffix = suffix
        self.mapping: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        """Load existing channel_ids.json safely and reserve ID 01 for MAIN TV."""
        if self.path.exists():
            raw: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
            cleaned: dict[str, str] = {}
            used_ids: set[str] = set()

            for k, v in raw.items():
                key = normalize_channel_key(str(k), self.suffix)
                cid = str(v).strip()
                if key == "MAIN TV":
                    cleaned["MAIN TV"] = "01"
                    used_ids.add("01")
                    continue
                if cid == "01" or cid in used_ids or not cid.isdigit():
                    continue
                formatted = format_channel_id(int(cid))
                cleaned[key] = formatted
                used_ids.add(formatted)

            self.mapping = cleaned
        self.mapping["MAIN TV"] = "01"

    def _next_available_id(self) -> str:
        used = {
            int(v)
            for v in self.mapping.values()
            if str(v).isdigit() and int(v) >= 2
        }
        candidate = 2
        while candidate in used:
            candidate += 1
        return format_channel_id(candidate)

    def get_or_assign_id(self, channel_name: str, preferred_id: str | None = None) -> str:
        """Return existing ID for a canonical channel or assign the next free ID."""
        key = normalize_channel_key(channel_name, self.suffix)
        if key == "MAIN TV":
            self.mapping["MAIN TV"] = "01"
            return "01"

        if key in self.mapping:
            existing = self.mapping[key]
            if existing != "01":
                return existing

        if preferred_id and preferred_id.isdigit() and int(preferred_id) >= 2:
            candidate = format_channel_id(int(preferred_id))
            if candidate not in self.mapping.values():
                self.mapping[key] = candidate
                return candidate

        assigned = self._next_available_id()
        self.mapping[key] = assigned
        return assigned

    def save(self) -> None:
        """Persist channel_ids.json atomically."""
        ordered = {"MAIN TV": "01"}
        rest = sorted(
            ((k, v) for k, v in self.mapping.items() if k != "MAIN TV"),
            key=lambda item: int(item[1]) if item[1].isdigit() else 999999,
        )
        for k, v in rest:
            ordered[k] = v
        atomic_write_text(self.path, json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
