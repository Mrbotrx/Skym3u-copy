"""Validation and atomic file-writing helpers for VIPMOD_KB."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ALLOWED_GROUPS = {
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
}


def is_valid_url(url: str) -> bool:
    """Validate basic HTTP/HTTPS stream URL structure."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def sanitize_attr(value: str) -> str:
    """Sanitize EXTINF attribute values to prevent quote/newline injection."""
    if not value:
        return ""
    return re.sub(r"[\r\n\"]+", " ", str(value)).strip()


def sanitize_channel_name(name: str) -> str:
    """Clean control characters and extra whitespace from a channel name."""
    if not name:
        return "UNKNOWN"
    cleaned = re.sub(r"[\r\n]+", " ", str(name))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "UNKNOWN"


def validate_settings(settings: dict[str, Any]) -> None:
    """Validate required configuration values before generation."""
    required_keys = [
        "project_name",
        "developer",
        "timezone",
        "channel_suffix",
        "main_channel_id",
        "main_channel_name",
        "main_playlist",
        "max_workers",
        "request_timeout",
        "retry_attempts",
    ]
    missing = [k for k in required_keys if k not in settings]
    if missing:
        raise ValueError(f"Missing required settings keys: {', '.join(missing)}")

    if int(settings["max_workers"]) < 1:
        raise ValueError("max_workers must be >= 1")
    if int(settings["request_timeout"]) < 1:
        raise ValueError("request_timeout must be >= 1")
    if int(settings["retry_attempts"]) < 0:
        raise ValueError("retry_attempts must be >= 0")


def validate_playlist_content(content: str) -> bool:
    """Verify generated M3U8 output has a header and at least MAIN TV."""
    if not content or not content.startswith("#EXTM3U"):
        return False
    if "#EXTINF:" not in content:
        return False
    if 'tvg-id="01"' not in content:
        return False
    return True


def atomic_write_text(target_path: Path, content: str, encoding: str = "utf-8") -> None:
    """Atomically write UTF-8 text using a temp file and os.replace."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".vipmod_", suffix=".tmp", dir=str(target_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
