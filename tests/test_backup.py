from src.backup_manager import deduplicate_streams, filter_working_streams


def test_backup_dedup_and_order():
    urls = [
        "https://example.com/p.m3u8",
        "https://example.com/p.m3u8",
        "not-a-url",
        "https://example.com/b1.m3u8",
        "https://example.com/b2.m3u8",
    ]
    deduped = deduplicate_streams(urls)
    assert deduped == [
        "https://example.com/p.m3u8",
        "https://example.com/b1.m3u8",
        "https://example.com/b2.m3u8",
    ]
    validity = {
        "https://example.com/p.m3u8": True,
        "https://example.com/b1.m3u8": False,
        "https://example.com/b2.m3u8": True,
    }
    assert filter_working_streams(deduped, validity) == [
        "https://example.com/p.m3u8",
        "https://example.com/b2.m3u8",
    ]
