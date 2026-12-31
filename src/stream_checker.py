"""Concurrent HTTP/HLS stream validator avoiding false HTTP-200 positives."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterable

import requests

from src.validators import is_valid_url

logger = logging.getLogger(__name__)

MEDIA_HINTS = (".m3u8", ".m3u", ".ts", ".mp4", ".aac", ".m4s", ".mpd")
MEDIA_CONTENT_TYPES = (
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
    "video/mp2t",
    "video/mp4",
    "application/octet-stream",
)


def _looks_like_playlist_or_media(url: str, content_type: str, body_snippet: str) -> bool:
    lower_url = url.lower()
    lower_ct = content_type.lower()

    if "#extm3u" in body_snippet or "#ext-x-stream-inf" in body_snippet:
        return True
    if any(ct in lower_ct for ct in MEDIA_CONTENT_TYPES):
        return True
    if any(hint in lower_url for hint in MEDIA_HINTS):
        if "<html" in body_snippet or "<!doctype html" in body_snippet:
            return False
        return True
    return False


def check_stream_url(url: str, timeout: int = 15, retry_attempts: int = 1) -> bool:
    """Validate whether a stream URL is reachable and plausibly playable."""
    if not is_valid_url(url):
        return False

    headers = {
        "User-Agent": "VIPMOD-KB-Checker/1.0",
        "Range": "bytes=0-2048",
        "Accept": "*/*",
    }

    for _ in range(max(1, retry_attempts + 1)):
        try:
            with requests.get(
                url,
                headers=headers,
                timeout=timeout,
                allow_redirects=True,
                stream=True,
            ) as resp:
                if resp.status_code not in {200, 206}:
                    continue
                content_type = resp.headers.get("Content-Type", "")
                chunk = b""
                for part in resp.iter_content(chunk_size=2048):
                    if part:
                        chunk = part
                        break
                snippet = chunk.decode("utf-8", errors="ignore").lower()
                if _looks_like_playlist_or_media(resp.url, content_type, snippet):
                    return True
        except requests.RequestException:
            continue

    return False


def validate_streams_concurrent(
    urls: Iterable[str],
    max_workers: int = 10,
    timeout: int = 15,
    retry_attempts: int = 1,
) -> dict[str, bool]:
    """Check unique stream URLs concurrently and return a url -> is_valid map."""
    unique_urls = list(dict.fromkeys(u.strip() for u in urls if is_valid_url(u)))
    results: dict[str, bool] = {}
    if not unique_urls:
        return results

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as executor:
        future_map = {
            executor.submit(check_stream_url, url, timeout, retry_attempts): url
            for url in unique_urls
        }
        for future in as_completed(future_map):
            url = future_map[future]
            try:
                results[url] = bool(future.result())
            except Exception as exc:
                logger.debug("Stream check error: %s", type(exc).__name__)
                results[url] = False

    return results
