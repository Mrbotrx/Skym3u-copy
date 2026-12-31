from pathlib import Path

from src.category_manager import CategoryManager


def test_category_detection_and_main_tv():
    cfg = Path(__file__).resolve().parent.parent / "config" / "categories.json"
    mgr = CategoryManager(cfg)
    assert mgr.detect_group("MAIN TV", existing_group="News", is_permanent_main=True) == "Pro"
    assert mgr.detect_group("SOMOY TV", existing_group="") == "Bangladesh"
    assert mgr.detect_group("MYSTERY FEED", existing_group="") == "Others"
