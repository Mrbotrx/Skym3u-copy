import os
import re
import time
import requests
import concurrent.futures

from datetime import datetime, timezone
from urllib.parse import urlparse

# ==========================================
# SPORTS_3 ADVANCED CONFIGURATION
# ==========================================

PROJECT_NAME = "SPORTS_3"

PLAYLIST_NAME = "KB_Sports"

# Source URL is stored in GitHub Secrets.
SOURCE_URL = os.environ.get("KB_SPORTS_SOURCE_URL", "")

OUTPUT_FILE = "IPTVLINKS/Sports-kb.m3u"

MAX_CHANNELS = 250

MAX_WORKERS = 40

TIMEOUT = (4, 4)

FAST_LIMIT = 2.5

# ==========================================
# PERSONAL INFORMATION
# ==========================================

LOGO_URL = (
    "https://raw.githubusercontent.com/Mrbotrx/"
    "Mrbotrx/refs/heads/main/IPTV_LINKS_LOGO.jpg"
)

KALLYAN_VIDEO = (
    "https://github.com/Mrbotrx/Mrbotrx/raw/"
    "refs/heads/main/IPTV_LINKS_VIDEO.mp4"
)

FACEBOOK = "https://www.facebook.com/kallyan.biswas.29"

TELEGRAM_CHANNEL = "https://t.me/iptvlinksm3u8"

TELEGRAM_GROUP = "https://t.me/+3jQXyzee8EBiMjE1"

# ==========================================
# REQUEST SETTINGS
# ==========================================

HEADERS = {
    "User-Agent": "Mozilla/5.0 SPORTS_3 IPTV Checker",
    "Accept": "*/*",
    "Connection": "close"
}

# ==========================================
# COUNTRY PRIORITY
# ==========================================

COUNTRY_PRIORITY = {
    "BD": 0,
    "IN": 1
}

# ==========================================
# SPORTS KEYWORDS
# ==========================================

SPORTS_KEYWORDS = [
    "sport",
    "sports",
    "cricket",
    "football",
    "soccer",
    "tennis",
    "espn",
    "star sports",
    "sony sports",
    "ten sports",
    "willow",
    "tnt sports",
    "sky sports",
    "bein sports",
    "fox sports",
    "sportsnet",
    "eurosport",
    "dazn",
    "golf",
    "racing",
    "olympic",
    "wwe",
    "nba",
    "nfl",
    "ipl",
    "icc",
    "bpl",
    "fifa"
]

# ==========================================
# HD PRIORITY
# ==========================================

HD_KEYWORDS = [
    "4k",
    "2160p",
    "uhd",
    "fhd",
    "1080p",
    "1080",
    "hd",
    "720p",
    "720"
]

# ==========================================
# HELPERS
# ==========================================

def log(message):
    print(f"[SPORTS_3] {message}")


def get_attr(line, key):

    pattern = rf'{re.escape(key)}="([^"]*)"'

    match = re.search(pattern, line, re.I)

    return match.group(1).strip() if match else ""


def is_sports_channel(name, group):

    text = (name + " " + group).lower()

    return any(
        keyword in text
        for keyword in SPORTS_KEYWORDS
    )


def get_hd_priority(name):

    name = name.lower()

    for index, keyword in enumerate(HD_KEYWORDS):

        if keyword in name:
            return index

    return len(HD_KEYWORDS)


def get_country_priority(country):

    country = country.upper().strip()

    return COUNTRY_PRIORITY.get(country, 2)


# ==========================================
# DOWNLOAD SOURCE
# ==========================================

def download_source():

    if not SOURCE_URL:

        raise RuntimeError(
            "KB_SPORTS_SOURCE_URL GitHub Secret is missing!"
        )

    log("Downloading playlist source...")

    response = requests.get(
        SOURCE_URL,
        headers=HEADERS,
        timeout=30
    )

    response.raise_for_status()

    if "#EXTM3U" not in response.text[:500]:

        raise RuntimeError("Invalid M3U source!")

    log("Source downloaded successfully.")

    return response.text


# ==========================================
# PARSE PLAYLIST
# ==========================================

def parse_playlist(content):

    channels = []

    lines = content.splitlines()

    current_info = None

    for line in lines:

        line = line.strip()

        if not line:
            continue

        if line.startswith("#EXTINF:"):

            current_info = line

        elif (
            current_info
            and not line.startswith("#")
            and line.startswith(("http://", "https://"))
        ):

            name = current_info.split(",", 1)[-1].strip()

            group = get_attr(
                current_info,
                "group-title"
            )

            country = get_attr(
                current_info,
                "tvg-country"
            )

            logo = get_attr(
                current_info,
                "tvg-logo"
            )

            tvg_id = get_attr(
                current_info,
                "tvg-id"
            )

            if is_sports_channel(name, group):

                channels.append({

                    "name": name,
                    "url": line,
                    "group": group,
                    "country": country,
                    "logo": logo,
                    "original_id": tvg_id

                })

            current_info = None

    log(f"Sports candidates found: {len(channels)}")

    return channels


# ==========================================
# STREAM SPEED CHECK
# ==========================================

def check_stream(channel):

    url = channel["url"]

    start = time.monotonic()

    try:

        with requests.get(
            url,
            headers={
                **HEADERS,
                "Range": "bytes=0-1023"
            },
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        ) as response:

            if response.status_code not in (200, 206):

                return None

            content_type = response.headers.get(
                "Content-Type", ""
            ).lower()

            if "text/html" in content_type:

                return None

            first_chunk = next(
                response.iter_content(chunk_size=512),
                b""
            )

            elapsed = time.monotonic() - start

            if not first_chunk:
                return None

            if elapsed > FAST_LIMIT:
                return None

            channel["speed"] = round(elapsed, 3)

            channel["hd_priority"] = get_hd_priority(
                channel["name"]
            )

            return channel

    except requests.RequestException:

        return None

    except Exception:

        return None


# ==========================================
# PARALLEL STREAM TEST
# ==========================================

def find_working_channels(channels):

    log("Starting super-fast stream checking...")

    working = []

    total = len(channels)

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {

            executor.submit(check_stream, channel): channel

            for channel in channels

        }

        completed = 0

        for future in concurrent.futures.as_completed(futures):

            completed += 1

            result = future.result()

            if result:

                working.append(result)

            if completed % 25 == 0:

                log(
                    f"Checked {completed}/{total} | "
                    f"Working: {len(working)}"
                )

    log(f"Working fast channels: {len(working)}")

    return working


# ==========================================
# DUPLICATE REMOVAL
# ==========================================

def remove_duplicates(channels):

    unique = []

    seen_urls = set()

    seen_names = set()

    for channel in channels:

        url = channel["url"].strip()

        name = re.sub(
            r"\s+",
            " ",
            channel["name"].lower()
        ).strip()

        if url in seen_urls:
            continue

        if name in seen_names:
            continue

        seen_urls.add(url)

        seen_names.add(name)

        unique.append(channel)

    return unique


# ==========================================
# PRIORITY SORTING
# ==========================================

def sort_channels(channels):

    return sorted(

        channels,

        key=lambda channel: (

            get_country_priority(
                channel["country"]
            ),

            channel["hd_priority"],

            channel["speed"]

        )

    )


# ==========================================
# CHANNEL FORMAT
# ==========================================

def make_channel_name(name):

    name = re.sub(
        r"\s*❣️KB\s*$",
        "",
        name,
        flags=re.I
    ).strip()

    return name + " ❣️KB"


def make_group(group):

    groups = [
        item.strip()
        for item in group.split(";")
        if item.strip()
    ]

    if not any(g.lower() == "sports" for g in groups):

        groups.insert(0, "Sports")

    if not groups:

        groups = ["Sports"]

    return ";".join(dict.fromkeys(groups))


def make_extinf(channel, number):

    channel_id = f"{number:03d}"

    name = make_channel_name(
        channel["name"]
    )

    logo = channel["logo"] or LOGO_URL

    group = make_group(
        channel["group"]
    )

    return (
        f'#EXTINF:-1 '
        f'tvg-id="{channel_id}" '
        f'tvg-name="{name}" '
        f'tvg-logo="{logo}" '
        f'group-title="{group}",'
        f'{channel_id} | {name}'
    )


# ==========================================
# KALLYAN TV
# ==========================================

def add_kallyan_tv():

    return {

        "name": "KALLYAN TV",

        "url": KALLYAN_VIDEO,

        "group": "Sports;All",

        "country": "BD",

        "logo": LOGO_URL,

        "speed": 0,

        "hd_priority": 0

    }


# ==========================================
# GENERATE PLAYLIST
# ==========================================

def generate_playlist(channels):

    os.makedirs(
        os.path.dirname(OUTPUT_FILE),
        exist_ok=True
    )

    # Remove duplicate channels.
    channels = remove_duplicates(channels)

    # Sort Bangladesh, India and other countries.
    channels = sort_channels(channels)

    # Reserve one slot for KALLYAN TV.
    channels = channels[:MAX_CHANNELS - 1]

    # Add permanent KALLYAN TV.
    channels.append(add_kallyan_tv())

    total = len(channels)

    log(f"Final channel count: {total}")

    now = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d %H:%M UTC")

    output = []

    output.append("#EXTM3U")

    output.append(f"#PLAYLIST: {PLAYLIST_NAME}")

    output.append(f"#PROJECT: {PROJECT_NAME}")

    output.append(f"#CHANNELS: {total}")

    output.append(f"#UPDATED: {now}")

    output.append("#CREATED BY: KALLYAN BISWAS")

    output.append(f"#FACEBOOK: {FACEBOOK}")

    output.append(f"#TELEGRAM: {TELEGRAM_CHANNEL}")

    output.append(f"#TELEGRAM GROUP: {TELEGRAM_GROUP}")

    output.append("")

    for index, channel in enumerate(channels, start=1):

        output.append(
            make_extinf(channel, index)
        )

        output.append(
            channel["url"]
        )

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "\n".join(output) + "\n"
        )

    log("=" * 45)

    log("SPORTS_3 BUILD COMPLETE")

    log(f"Playlist: {PLAYLIST_NAME}")

    log(f"Channels: {total}")

    log(f"Output: {OUTPUT_FILE}")

    log("=" * 45)


# ==========================================
# MAIN
# ==========================================

def main():

    log("SPORTS_3 STARTED")

    content = download_source()

    channels = parse_playlist(content)

    if not channels:

        raise RuntimeError(
            "No Sports channels found. Old playlist preserved."
        )

    working = find_working_channels(channels)

    if not working:

        raise RuntimeError(
            "No fast working channels found. Old playlist preserved."
        )

    generate_playlist(working)


if __name__ == "__main__":

    main()
