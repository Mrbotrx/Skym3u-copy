import json
from pathlib import Path

from src.category_manager import CategoryManager
from src.channel_id_manager import ChannelIdManager
from src.channel_manager import build_managed_channels
from src.m3u_parser import parse_m3u
from src.permanent_manager import load_permanent_channels
from src.playlist_generator import write_playlists


def test_end_to_end_generation_and_atomic_output(tmp_path: Path):
    repo_root = Path(__file__).resolve().parent.parent
    settings = json.loads((repo_root / "config" / "settings.json").read_text(encoding="utf-8"))
    settings["playlists_dir"] = "playlists"

    perm_path = tmp_path / "permanent_channels.json"
    perm_path.write_text(
        (repo_root / "config" / "permanent_channels.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    perms = load_permanent_channels(perm_path)
    id_mgr = ChannelIdManager(tmp_path / "channel_ids.json", suffix="🔰KB★")
    cat_mgr = CategoryManager(repo_root / "config" / "categories.json")

    parsed = parse_m3u(
        '#EXTM3U\n#EXTINF:-1 tvg-logo="https://example.com/l.png" group-title="Sports",T SPORTS\nhttps://example.com/ts.m3u8\n'
    )
    channels = build_managed_channels(parsed, perms, id_mgr, cat_mgr, suffix="🔰KB★")
    summary = write_playlists(tmp_path, settings, channels, permanent_count=len(perms))

    main_file = tmp_path / "Vipmod_kb.m3u8"
    assert main_file.exists()
    text = main_file.read_text(encoding="utf-8")
    assert 'tvg-id="01"' in text
    assert "MAIN TV 🔰KB★" in text
    assert "T SPORTS 🔰KB★" in text
    assert summary["main_channels"] == 2
