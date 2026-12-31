"""Secure source playlist fetcher with retries and redirect support."""

from __future__ import annotations

import logging
import os
import time
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.validators import is_valid_url

logger = logging.getLogger(__name__)


class ApiFetchError(RuntimeError):
    """Raised when the hidden source playlist cannot be retrieved safely."""


def _build_session(retry_attempts: int) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=max(0, retry_attempts),
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update(
        {
            "User-Agent": "VIPMOD-KB-Fetcher/1.0 (+https://github.com/Mrbotrx/Skym3u-copy)",
            "Accept": "*/*",
        }
    )
    return session


def fetch_source_playlist(
    source_url: Optional[str] = None,
    timeout: int = 15,
    retry_attempts: int = 2,
) -> str:
    """Fetch the M3U/M3U8 playlist from PLAYLIST_SOURCE_URL without logging the URL."""
    url = (source_url or os.environ.get("PLAYLIST_SOURCE_URL", "")).strip()
    if not is_valid_url(url):
        raise ApiFetchError("PLAYLIST_SOURCE_URL is missing or invalid.")

    session = _build_session(retry_attempts=retry_attempts)
    last_error: Optional[Exception] = None

    for attempt in range(retry_attempts + 1):
        try:
            response = session.get(url, timeout=timeout, allow_redirects=True)
            if 200 <= response.status_code < 300:
                response.encoding = response.encoding or "utf-8"
                text = response.text
                if not text or ("#EXTM3U" not in text and "#EXTINF:" not in text):
                    raise ApiFetchError("Source response did not contain valid M3U/M3U8 data.")
                return text
            last_error = ApiFetchError(f"Source returned HTTP {response.status_code}.")
        except Exception as exc:
            last_error = exc
            logger.warning("Source fetch attempt %d/%d failed.", attempt + 1, retry_attempts + 1)
            if attempt < retry_attempts:
                time.sleep(min(2**attempt, 5))
        finally:
            if attempt == retry_attempts:
                session.close()

    raise ApiFetchError("Unable to fetch source playlist after retries.") from last_error
