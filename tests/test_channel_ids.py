from pathlib import Path

from src.channel_id_manager import ChannelIdManager


def test_persistent_ids_and_beyond_99(tmp_path: Path):
    id_file = tmp_path / "channel_ids.json"
    mgr = ChannelIdManager(id_file, suffix="🔰KB★")
    assert mgr.get_or_assign_id("MAIN TV") == "01"
    id_a = mgr.get_or_assign_id("STAR JALSHA")
    id_b = mgr.get_or_assign_id("ZEE BANGLA")
    assert id_a != "01" and id_b != "01" and id_a != id_b

    assigned = {mgr.get_or_assign_id(f"CH {i}") for i in range(105)}
    assert "01" not in assigned
    assert len(assigned) == 105

    mgr.save()
    reloaded = ChannelIdManager(id_file, suffix="🔰KB★")
    assert reloaded.get_or_assign_id("STAR JALSHA") == id_a
