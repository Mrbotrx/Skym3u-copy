from src.m3u_parser import parse_m3u
from src.validators import validate_playlist_content


def test_parse_m3u_and_m3u8_multi_stream():
    sample = """#EXTM3U
#EXTINF:-1 tvg-id="10" tvg-name="NEWS TV" tvg-logo="https://example.com/logo.png" group-title="News",NEWS TV
https://example.com/primary.m3u8
#EXTINF:-1 tvg-id="10" tvg-name="NEWS TV" tvg-logo="https://example.com/logo.png" group-title="News",NEWS TV
https://example.com/backup.m3u8
INVALID_LINE
"""
    entries = parse_m3u(sample)
    assert len(entries) == 2
    assert entries[0].url == "https://example.com/primary.m3u8"
    assert entries[1].url == "https://example.com/backup.m3u8"
    assert entries[0].group_title == "News"


def test_validate_playlist_content_utf8_and_main_tv():
    content = '#EXTM3U\n#EXTINF:-1 tvg-id="01" group-title="Pro",MAIN TV 🔰KB★\nhttps://example.com/main.mp4\n'
    assert validate_playlist_content(content) is True
    assert validate_playlist_content("#EXTM3U\n") is False
