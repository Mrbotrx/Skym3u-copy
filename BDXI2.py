import os
import re
import time
import hashlib
import logging
import requests

from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed

# ==========================================
# BDXI2 ADVANCED IPTV GENERATOR
# ==========================================

APP_NAME = "BDXI2"

# Source URL GitHub Secrets থেকে আসবে
SOURCE_URL = os.getenv("IPTV_SOURCE_URL", "").strip()

OUTPUT_DIR = "IPTVLINKS"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "kingofkb.m3u")

LOGO_URL = (
    "https://raw.githubusercontent.com/Mrbotrx/Mrbotrx/"
    "refs/heads/main/IPTV_LINKS_LOGO.jpg"
)

KALLYAN_URL = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/refs/heads/main/"
    "IPTV_LINKS_VIDEO.mp4"
)

THREADS = 60
TIMEOUT = 12

FAST_LIMIT = 2.5
SLOW_LIMIT = 8.0

USER_AGENT = "VLC/3.0.20 LibVLC/3.0.20"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Range": "bytes=0-4095",
}

os.makedirs(OUTPUT_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(message)s"
)

# ==========================================
# SESSION
# ==========================================

def create_session():
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


# ==========================================
# PLAYLIST DOWNLOAD
# ==========================================

def download_playlist():

    if not SOURCE_URL:
        raise RuntimeError(
            "IPTV_SOURCE_URL GitHub Secret is missing!"
        )

    logging.info("Downloading IPTV source...")

    response = requests.get(
        SOURCE_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=60
    )

    response.raise_for_status()

    content = response.text.lstrip("\ufeff")

    if "#EXTM3U" not in content[:500]:
        raise RuntimeError("Invalid M3U playlist!")

    logging.info(
        "Source downloaded: %s bytes",
        len(response.content)
    )

    return content


# ==========================================
# M3U PARSER
# ==========================================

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


# ==========================================
# ATTRIBUTE EXTRACTOR
# ==========================================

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

    return get_attribute(info, "tvg-name")


def get_channel_data(channel):

    info = channel["info"]

    name = get_channel_name(info)

    tvg_name = get_attribute(info, "tvg-name")
    language = get_attribute(info, "tvg-language")
    country = get_attribute(info, "tvg-country")
    group = get_attribute(info, "group-title")

    search = " ".join([
        name,
        tvg_name,
        language,
        country,
        group
    ]).lower()

    return {
        "name": name,
        "language": language.lower(),
        "country": country.lower(),
        "group": group,
        "search": search
    }


# ==========================================
# AUTOMATIC CATEGORY DETECTION
# ==========================================

def detect_category(channel):

    data = get_channel_data(channel)

    search = data["search"]

    country = data["country"]
    language = data["language"]

    # Bangladesh / Bangla
    bangla_words = [
        "bangla",
        "bengali",
        "bangladesh",
        "bd ",
        " bd",
        "zee bangla",
        "star jalsha",
        "sun bangla"
    ]

    is_bangla = (
        country in ["bd", "bangladesh"]
        or language in ["bn", "ben", "bengali", "bangla"]
        or any(word in search for word in bangla_words)
    )

    if is_bangla:
        return "Bangla", True

    # India / Hindi
    india_words = [
        "india",
        "indian",
        "hindi",
        "sony",
        "star plus",
        "colors",
        "zee tv",
        "dd national"
    ]

    is_india = (
        country in ["in", "india"]
        or language in ["hi", "hin", "hindi"]
        or any(word in search for word in india_words)
    )

    if is_india:
        return "Hindi" if (
            language in ["hi", "hin", "hindi"]
            or "hindi" in search
        ) else "India", False

    # Music
    music_words = [
        "music",
        "songs",
        "song",
        "mtv",
        "music channel",
        "melody"
    ]

    if any(word in search for word in music_words):
        return "Music", False

    # Movies
    movie_words = [
        "movie",
        "movies",
        "cinema",
        "film",
        "films",
        "picture",
        "action movies"
    ]

    if any(word in search for word in movie_words):
        return "Movie", False

    return None, False


# ==========================================
# STREAM TEST
# ==========================================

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

        elapsed = time.perf_counter() - start

        if response.status_code not in [200, 206]:
            response.close()
            return None

        first_chunk = next(
            response.iter_content(4096),
            b""
        )

        response.close()

        if not first_chunk:
            return None

        # HTML error pages are not valid streams
        if b"<html" in first_chunk[:500].lower():
            return None

        if b"access denied" in first_chunk[:1000].lower():
            return None

        if elapsed <= FAST_LIMIT:
            speed = "fast"

        elif elapsed <= SLOW_LIMIT:
            speed = "slow"

        else:
            speed = "medium"

        return {
            "channel": channel,
            "speed": speed,
            "response_time": round(elapsed, 3)
        }

    except requests.RequestException:
        return None

    except Exception:
        return None

    finally:
        session.close()


# ==========================================
# CHANNEL FILTER
# ==========================================

def select_channels(channels):

    logging.info("Starting automatic category detection...")

    candidates = []

    for channel in channels:

        category, is_bangla = detect_category(channel)

        if not category:
            continue

        channel["category"] = category
        channel["is_bangla"] = is_bangla

        candidates.append(channel)

    logging.info(
        "Selected candidates: %s",
        len(candidates)
    )

    working = []

    logging.info("Checking live streams...")

    with ThreadPoolExecutor(
        max_workers=THREADS
    ) as executor:

        futures = {
            executor.submit(check_stream, channel): channel
            for channel in candidates
        }

        completed = 0

        for future in as_completed(futures):

            completed += 1

            result = future.result()

            if result:
                working.append(result)

            if completed % 100 == 0:

                logging.info(
                    "Checked %s/%s | Working: %s",
                    completed,
                    len(futures),
                    len(working)
                )

    return working


# ==========================================
# DUPLICATE FILTER
# ==========================================

def remove_duplicates(channels):

    seen = set()
    output = []

    for item in channels:

        channel = item["channel"]

        # Bangladesh / Bangla duplicates are retained
        if channel["is_bangla"]:
            output.append(item)
            continue

        key = hashlib.sha256(
            channel["url"].strip().lower().encode()
        ).hexdigest()

        if key in seen:
            continue

        seen.add(key)
        output.append(item)

    return output


# ==========================================
# SPEED FILTER
# ==========================================

def apply_speed_filter(channels):

    output = []

    for item in channels:

        channel = item["channel"]

        if channel["is_bangla"]:
            output.append(item)
            continue

        if item["speed"] in ["fast", "slow"]:
            output.append(item)

    return output


# ==========================================
# FINAL M3U GENERATOR
# ==========================================

def format_channel(item):

    channel = item["channel"]

    info = channel["info"]

    category = channel["category"]
    speed = item["speed"]

    name = get_channel_name(info)

    # Add KB branding
    if not name.endswith("(✘KB✔)"):
        name = name + " (✘KB✔)"

    logo = get_attribute(info, "tvg-logo")
    tvg_id = get_attribute(info, "tvg-id")

    if not logo:
        logo = LOGO_URL

    group = f"{category} ({speed})"

    return (
        f'#EXTINF:-1 tvg-id="{tvg_id}" '
        f'tvg-name="{name}" '
        f'tvg-logo="{logo}" '
        f'group-title="{group}", {name}\n'
        f'{channel["url"]}\n'
    )


# ==========================================
# KALLYAN TV CHECK
# ==========================================

def add_kallyan_tv(output):

    channel = {
        "info": (
            '#EXTINF:-1 tvg-id="01" '
            'tvg-name="KALLYAN TV" '
            f'tvg-logo="{LOGO_URL}" '
            'group-title="KALLYAN TV", KALLYAN TV'
        ),
        "url": KALLYAN_URL
    }

    result = check_stream(channel)

    if result:

        output.append(
            f'#EXTINF:-1 tvg-id="01" '
            f'tvg-name="KALLYAN TV (✘KB✔)" '
            f'tvg-logo="{LOGO_URL}" '
            f'group-title="KALLYAN TV ({result["speed"]})", '
            f'KALLYAN TV (✘KB✔)\n'
            f'{KALLYAN_URL}\n'
        )

        logging.info("KALLYAN TV verified and added.")

    else:
        logging.warning(
            "KALLYAN TV is currently unavailable."
        )


# ==========================================
# HEADER
# ==========================================

def create_header():

    return """#EXTM3U
# ==========================================
# BDXI2 ADVANCED IPTV GENERATOR
# PROJECT OWNER: KALLYAN BISWAS
# FACEBOOK: www.Facebook.com/kallyan.biswas.29
# TELEGRAM CHANNEL: https://t.me/iptvlinksm3u8
# TELEGRAM GROUP: https://t.me/+3jQXyzee8EBiMjE1
# AUTO CATEGORY SYSTEM
# FAST / SLOW / BANGLA SPECIAL FILTER
# ==========================================

"""


# ==========================================
# MAIN
# ==========================================

def main():

    start = time.time()

    logging.info("BDXI2 SYSTEM STARTED")

    # 1. Download
    content = download_playlist()

    # 2. Parse
    channels = parse_playlist(content)

    logging.info(
        "Total source channels: %s",
        len(channels)
    )

    # 3. Category + Working Check
    working = select_channels(channels)

    # 4. Speed filtering
    working = apply_speed_filter(working)

    # 5. Duplicate filtering
    working = remove_duplicates(working)

    # 6. Generate output
    playlist = create_header()

    for item in working:
        playlist += format_channel(item)

    # 7. KALLYAN TV
    extra = []
    add_kallyan_tv(extra)
    playlist += "\n".join(extra)

    # 8. Save
    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(playlist)

    elapsed = round(time.time() - start, 2)

    logging.info("=" * 40)
    logging.info("BDXI2 COMPLETED")
    logging.info("Working channels: %s", len(working))
    logging.info("Output: %s", OUTPUT_FILE)
    logging.info("Execution time: %s seconds", elapsed)
    logging.info("=" * 40)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        logging.exception(
            "BDXI2 ERROR: %s",
            error
        )

        raise
