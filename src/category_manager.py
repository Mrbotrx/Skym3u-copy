"""Automatic category and group-title classification."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_GROUPS = [
    "Bangladesh",
    "India",
    "Pakistan",
    "International",
    "Sports",
    "News",
    "Entertainment",
    "Movies",
    "Music",
    "Kids",
    "Documentary",
    "Religious",
    "Lifestyle",
    "Education",
    "Pro",
    "Others",
]


class CategoryManager:
    """Resolves channel groups using aliases, metadata, and keyword rules."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.allowed_groups = list(DEFAULT_GROUPS)
        self.aliases: dict[str, str] = {}
        self.keywords: dict[str, list[str]] = {}
        if config_path and config_path.exists():
            data: dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))
            if data.get("allowed_groups"):
                self.allowed_groups = list(data["allowed_groups"])
            self.aliases = {
                str(k).strip().lower(): str(v).strip()
                for k, v in data.get("group_aliases", {}).items()
            }
            self.keywords = {
                str(k).strip(): [str(w).lower() for w in v]
                for k, v in data.get("keywords", {}).items()
            }

    def detect_group(
        self,
        channel_name: str,
        existing_group: str = "",
        is_permanent_main: bool = False,
    ) -> str:
        """Return a valid group-title for a channel."""
        if is_permanent_main:
            return "Pro"

        raw_group = (existing_group or "").strip()
        if raw_group in self.allowed_groups:
            return raw_group
        if raw_group.lower() in self.aliases:
            mapped = self.aliases[raw_group.lower()]
            if mapped in self.allowed_groups:
                return mapped

        haystack = f"{channel_name} {raw_group}".lower()
        for group, words in self.keywords.items():
            if group not in self.allowed_groups:
                continue
            if any(word in haystack for word in words):
                return group

        return "Others"
