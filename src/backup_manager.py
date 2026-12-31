"""Multiple stream backup deduplication and ordering helpers."""

from __future__ import annotations

from typing import Iterable

from src.validators import is_valid_url


def deduplicate_streams(urls: Iterable[str]) -> list[str]:
    """Preserve stream order while removing invalid and duplicate URLs."""
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in urls:
        url = (raw or "").strip()
        if not is_valid_url(url) or url in seen:
            continue
        seen.add(url)
        ordered.append(url)
    return ordered


def filter_working_streams(urls: Iterable[str], validity_map: dict[str, bool]) -> list[str]:
    """Keep only URLs confirmed valid by the stream checker, preserving order."""
    ordered = deduplicate_streams(urls)
    return [url for url in ordered if validity_map.get(url, False)]
