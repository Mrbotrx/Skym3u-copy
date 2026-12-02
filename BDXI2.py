import os
import re
import time
import logging
import hashlib
import requests

from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

# =====================================================
# BDXI2 ADVANCED IPTV GENERATOR
# OWNER: KALLYAN BISWAS
# =====================================================

APP_NAME = "BDXI2"

# =====================================================
# SOURCE CONFIGURATION
# =====================================================

SOURCE_URLS = [
    os.getenv("IPTV_SOURCE_URL", "").strip(),

    "https://raw.githubusercontent.com/Mrbotrx/BD-OTT-PLAYLIST/refs/heads/main/kb_go_playlist.m3u8"
]

SOURCE_URLS = list(dict.fromkeys(
    url for url in SOURCE_URLS if url
))

# =====================================================
# OUTPUT CONFIGURATION
# =====================================================

OUTPUT_DIR = "IPTVLINKS"

OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "kingofkb.m3u"
)

TEMP_FILE = OUTPUT_FILE + ".tmp"

LOGO_URL = (
    "https://raw.githubusercontent.com/Mrbotrx/Mrbotrx/"
    "refs/heads/main/IPTV_LINKS_LOGO.jpg"
)

KALLYAN_URL = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/refs/heads/main/"
    "IPTV_LINKS_VIDEO.mp4"
)

# =====================================================
# SCANNER CONFIGURATION
# =====================================================

THREADS = 40

TIMEOUT = 15

DOWNLOAD_TIMEOUT = 120

FAST_LIMIT = 2.5

SLOW_LIMIT = 8.0

USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Range": "bytes=0-8191"
}

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s"
)

# =====================================================
# POPULAR CHANNEL DATABASE
# =====================================================

POPULAR_INDIA = [
    "star plus",
    "star gold",
    "star bharat",
    "colors",
    "colors cineplex",
    "zee tv",
    "zee cinema",
    "zee action",
    "sony entertainment",
    "sony sab",
    "sony max",
    "sony max 2",
    "sony wah",
    "sony pal",
    "set",
    "dd national",
    "dd news",
    "aaj tak",
    "india tv",
    "ndtv",
    "republic bharat",
    "news18 india",
    "abp news",
    "tv9 bharatvarsh",
    "wion",
    "discovery india",
    "nat geo",
    "animal planet",
    "history tv",
    "star sports",
    "sports18",
    "sony sports",
    "dd sports"
]

POPULAR_MOVIES = [
    "star gold",
    "zee cinema",
    "sony max",
    "sony max 2",
    "colors cineplex",
    "movies now",
    "romedy now",
    "pictures",
    "zee action",
    "zee classic",
    "star gold select",
    "b4u movies",
    "bollywood hd",
    "cinema tv",
    "movie plus",
    "hbo",
    "cinemax",
    "paramount",
    "hollywood movies"
]

POPULAR_MUSIC = [
    "mtv",
    "mtv beats",
    "9xm",
    "9x music",
    "b4u music",
    "zoom",
    "mastiii",
    "music india",
    "music plus",
    "vh1",
    "channel v",
    "bollywood music"
]

BANGLA_KEYWORDS = [
    "bangla",
    "bengali",
    "bangladesh",
    "zee bangla",
    "star jalsha",
    "sun bangla",
    "sony aath",
    "colors bangla",
    "akash aath",
    "gazi tv",
    "t sports",
    "nagorik",
    "channel i",
    "ntv",
    "rtv",
    "jamuna tv",
    "somoy tv",
    "independent tv",
    "ekattor tv",
    "maasranga",
    "deepto tv",
    "boishakhi",
    "bijoy tv",
    "atn bangla",
    "banglavision"
]

HINDI_KEYWORDS = [
    "hindi",
    "star plus",
    "star bharat",
    "colors",
    "sony",
    "zee tv",
    "dd national",
    "aaj tak",
    "india tv",
    "abp news"
]

MUSIC_KEYWORDS = [
    "music",
    "songs",
    "song",
    "mtv",
    "music channel",
    "melody"
]

MOVIE_KEYWORDS = [
    "movie",
    "movies",
    "cinema",
    "film",
    "films"
]

# =====================================================
# SESSION
# =====================================================

def create_session():

    session = requests.Session()

    session.headers.update(HEADERS)

    return session


# =====================================================
# M3U PARSER
# =====================================================

def parse_playlist(content):

    channels = []

    metadata = None

    for line in content.splitlines():

        line = line.strip()

        if not line:
            continue

        if line.startswith("#EXTINF:"):

            metadata = line

        elif not line.startswith("#") and metadata:

            channels.append({
                "info": metadata,
                "url": line
            })

            metadata = None

    return channels


# =====================================================
# SOURCE DOWNLOADER
# =====================================================

def download_source(url, source_number):

    try:

        logging.info(
            "Downloading source %s...",
            source_number
        )

        response = requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT
            },
            timeout=DOWNLOAD_TIMEOUT
        )

        response.raise_for_status()

        content = response.text.lstrip("\ufeff")

        if "#EXTM3U" not in content[:500]:

            logging.warning(
                "Source %s is not a valid M3U.",
                source_number
            )

            return []

        channels = parse_playlist(content)

        logging.info(
            "Source %s imported %s channels.",
            source_number,
            len(channels)
        )

        return channels

    except requests.RequestException as error:

        logging.warning(
            "Source %s download failed: %s",
            source_number,
            error
        )

        return []


def download_all_sources():

    all_channels = []

    for number, url in enumerate(
        SOURCE_URLS,
        start=1
    ):

        channels = download_source(
            url,
            number
        )

        all_channels.extend(channels)

    if not all_channels:

        raise RuntimeError(
            "All IPTV sources failed!"
        )

    logging.info(
        "Total imported: %s",
        len(all_channels)
    )

    return all_channels


# =====================================================
# ATTRIBUTE EXTRACTOR
# =====================================================

def get_attribute(info, key):

    match = re.search(
        rf'{re.escape(key)}="([^"]*)"',
        info,
        re.I
    )

    return match.group(1).strip() if match else ""


def get_channel_name(info):

    if "," in info:

        return info.split(",", 1)[1].strip()

    return get_attribute(
        info,
        "tvg-name"
    )


def get_channel_data(channel):

    info = channel["info"]

    name = get_channel_name(info)

    return {

        "name": name,

        "language": get_attribute(
            info,
            "tvg-language"
        ).lower(),

        "country": get_attribute(
            info,
            "tvg-country"
        ).lower(),

        "group": get_attribute(
            info,
            "group-title"
        ),

        "logo": get_attribute(
            info,
            "tvg-logo"
        ),

        "search": " ".join([
            name,
            info
        ]).lower()
    }


# =====================================================
# KEYWORD MATCHING
# =====================================================

def contains_keyword(text, keywords):

    for keyword in keywords:

        pattern = (
            r"(?<![a-z0-9])"
            + re.escape(keyword)
            + r"(?![a-z0-9])"
        )

        if re.search(
            pattern,
            text,
            re.I
        ):

            return True

    return False


# =====================================================
# POPULARITY FILTER
# =====================================================

def is_popular_india(search):

    return contains_keyword(
        search,
        POPULAR_INDIA
    )


def is_popular_movie(search):

    return contains_keyword(
        search,
        POPULAR_MOVIES
    )


def is_popular_music(search):

    return contains_keyword(
        search,
        POPULAR_MUSIC
    )


# =====================================================
# AUTOMATIC CATEGORY DETECTION
# =====================================================

def detect_category(channel):

    data = get_channel_data(channel)

    search = data["search"]

    country = data["country"]

    language = data["language"]

    # BANGLADESH / BANGLA

    is_bangla = (

        country in [
            "bd",
            "bangladesh"
        ]

        or language in [
            "bn",
            "ben",
            "bengali",
            "bangla"
        ]

        or contains_keyword(
            search,
            BANGLA_KEYWORDS
        )
    )

    if is_bangla:

        return {
            "category": "Bangla",
            "bangla": True
        }

    # HINDI

    is_hindi = (

        language in [
            "hi",
            "hin",
            "hindi"
        ]

        or contains_keyword(
            search,
            HINDI_KEYWORDS
        )
    )

    # INDIA

    is_india = (

        country in [
            "in",
            "india"
        ]

        or is_hindi

        or "india" in search

        or "indian" in search
    )

    # POPULAR INDIA / HINDI

    if is_india:

        if not is_popular_india(search):

            return None

        return {
            "category": (
                "Hindi" if is_hindi else "India"
            ),
            "bangla": False
        }

    # POPULAR MUSIC

    if contains_keyword(
        search,
        MUSIC_KEYWORDS
    ):

        if is_popular_music(search):

            return {
                "category": "Music",
                "bangla": False
            }

        return None

    # POPULAR MOVIE

    if contains_keyword(
        search,
        MOVIE_KEYWORDS
    ):

        if is_popular_movie(search):

            return {
                "category": "Movie",
                "bangla": False
            }

        return None

    return None


# =====================================================
# STREAM WORKING CHECK
# =====================================================

def check_stream(channel):

    url = channel["url"]

    session = create_session()

    start = time.perf_counter()

    try:

        response = session.get(
            url,
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        )

        response.raise_for_status()

        elapsed = time.perf_counter() - start

        if response.status_code not in [
            200,
            206
        ]:

            response.close()

            return None

        content_type = response.headers.get(
            "Content-Type",
            ""
        ).lower()

        first_chunk = next(
            response.iter_content(4096),
            b""
        )

        response.close()

        if not first_chunk:

            return None

        first_lower = first_chunk[:1500].lower()

        # Reject common error pages

        if (
            b"<html" in first_lower
            or b"access denied" in first_lower
            or b"404 not found" in first_lower
        ):

            return None

        # HLS basic validation

        is_hls = (
            ".m3u8" in url.lower()
            or "mpegurl" in content_type
        )

        if is_hls:

            if b"#EXTM3U" not in first_chunk:

                return None

        # Speed classification

        if elapsed <= FAST_LIMIT:

            speed = "fast"

        elif elapsed <= SLOW_LIMIT:

            speed = "slow"

        else:

            speed = "medium"

        return {

            "channel": channel,

            "speed": speed,

            "response_time": round(
                elapsed,
                3
            )
        }

    except Exception:

        return None

    finally:

        session.close()


# =====================================================
# CHANNEL CANDIDATES
# =====================================================

def prepare_candidates(channels):

    candidates = []

    for channel in channels:

        if not channel["url"].lower().startswith(
            ("http://", "https://")
        ):

            continue

        category = detect_category(channel)

        if not category:

            continue

        channel["category"] = category["category"]

        channel["is_bangla"] = category["bangla"]

        candidates.append(channel)

    return candidates


# =====================================================
# MULTITHREAD STREAM SCANNER
# =====================================================

def scan_channels(channels):

    candidates = prepare_candidates(channels)

    logging.info(
        "Matched categories: %s",
        len(candidates)
    )

    working = []

    with ThreadPoolExecutor(
        max_workers=THREADS
    ) as executor:

        futures = {

            executor.submit(
                check_stream,
                channel
            ): channel

            for channel in candidates

        }

        completed = 0

        for future in as_completed(futures):

            completed += 1

            try:

                result = future.result()

                if result:

                    working.append(result)

            except Exception:

                pass

            if completed % 100 == 0:

                logging.info(
                    "Checked %s/%s | Working: %s",
                    completed,
                    len(futures),
                    len(working)
                )

    return working


# =====================================================
# SPEED FILTER
# =====================================================

def filter_speed(channels):

    output = []

    for item in channels:

        channel = item["channel"]

        speed = item["speed"]

        # BANGLA:
        # FAST + SLOW + MEDIUM

        if channel["is_bangla"]:

            output.append(item)

            continue

        # OTHER CATEGORIES:
        # FAST + SLOW ONLY

        if speed in [
            "fast",
            "slow"
        ]:

            output.append(item)

    return output


# =====================================================
# DUPLICATE FILTER
# =====================================================

def remove_duplicates(channels):

    seen = set()

    output = []

    for item in channels:

        channel = item["channel"]

        # Bangladesh/Bangla:
        # Keep all working duplicates.

        if channel["is_bangla"]:

            output.append(item)

            continue

        # Other categories:
        # Remove duplicate stream URLs.

        key = hashlib.sha256(
            channel["url"].strip().lower().encode()
        ).hexdigest()

        if key in seen:

            continue

        seen.add(key)

        output.append(item)

    return output


# =====================================================
# M3U FORMATTER
# =====================================================

def format_channel(item):

    channel = item["channel"]

    data = get_channel_data(channel)

    category = channel["category"]

    speed = item["speed"]

    name = data["name"]

    logo = data["logo"] or LOGO_URL

    tvg_id = get_attribute(
        channel["info"],
        "tvg-id"
    )

    # Clean old branding

    name = re.sub(
        r"\s*\(✘KB✔\)$",
        "",
        name,
        flags=re.I
    ).strip()

    final_name = name + " (✘KB✔)"

    group = f"{category} ({speed})"

    return (
        f'#EXTINF:-1 '
        f'tvg-id="{tvg_id}" '
        f'tvg-name="{final_name}" '
        f'tvg-logo="{logo}" '
        f'group-title="{group}",'
        f'{final_name}\n'
        f'{channel["url"]}\n'
    )


# =====================================================
# KALLYAN TV - ALWAYS INCLUDED
# =====================================================

def add_kallyan_tv():

    # Always include this entry.
    # Availability is checked separately by players.

    return (
        f'#EXTINF:-1 '
        f'tvg-id="01" '
        f'tvg-name="KALLYAN TV (✘KB✔)" '
        f'tvg-logo="{LOGO_URL}" '
        f'group-title="KALLYAN TV",'
        f'KALLYAN TV (✘KB✔)\n'
        f'{KALLYAN_URL}\n'
    )


# =====================================================
# PLAYLIST HEADER
# =====================================================

def create_header():

    return """#EXTM3U
# ==========================================
# BDXI2 ADVANCED IPTV GENERATOR
# PROJECT OWNER: KALLYAN BISWAS
# FACEBOOK: www.Facebook.com/kallyan.biswas.29
# TELEGRAM CHANNEL: https://t.me/iptvlinksm3u8
# TELEGRAM GROUP: https://t.me/+3jQXyzee8EBiMjE1
# AUTOMATIC CATEGORY DETECTION
# FAST / SLOW / MEDIUM SCANNER
# BANGLA SPECIAL CHANNEL SYSTEM
# POPULAR INDIA / HINDI / MUSIC / MOVIE
# ==========================================

"""


# =====================================================
# MAIN ENGINE
# =====================================================

def main():

    start = time.time()

    logging.info(
        "BDXI2 SYSTEM STARTED"
    )

    # 1. Download both sources

    channels = download_all_sources()

    # 2. Working stream scan

    working = scan_channels(channels)

    # 3. Speed filtering

    working = filter_speed(working)

    # 4. Duplicate filtering

    working = remove_duplicates(working)

    # 5. Create playlist

    playlist = create_header()

    for item in working:

        playlist += format_channel(item)

    # 6. Always add KALLYAN TV

    playlist += add_kallyan_tv()

    # 7. Atomic save

    with open(
        TEMP_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(playlist)

    os.replace(
        TEMP_FILE,
        OUTPUT_FILE
    )

    # 8. Statistics

    fast_count = sum(
        1 for x in working
        if x["speed"] == "fast"
    )

    slow_count = sum(
        1 for x in working
        if x["speed"] == "slow"
    )

    medium_count = sum(
        1 for x in working
        if x["speed"] == "medium"
    )

    logging.info("=" * 45)

    logging.info("BDXI2 UPDATE COMPLETED")

    logging.info(
        "Imported: %s",
        len(channels)
    )

    logging.info(
        "Working: %s",
        len(working)
    )

    logging.info(
        "FAST: %s",
        fast_count
    )

    logging.info(
        "SLOW: %s",
        slow_count
    )

    logging.info(
        "MEDIUM: %s",
        medium_count
    )

    logging.info(
        "KALLYAN TV: ALWAYS INCLUDED"
    )

    logging.info(
        "OUTPUT: %s",
        OUTPUT_FILE
    )

    logging.info(
        "TIME: %s seconds",
        round(time.time() - start, 2)
    )

    logging.info("=" * 45)


if __name__ == "__main__":

    try:

        main()

    except Exception:

        logging.exception(
            "BDXI2 SYSTEM FAILED"
        )

        raise
