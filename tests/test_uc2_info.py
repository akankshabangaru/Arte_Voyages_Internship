"""Tests for the info icons on the extractor page."""

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "app" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = load("uc2_web_demo")
info = load("uc2_info")
PAGE_8000 = demo.render_page(demo.SAMPLES, False, "x").decode("utf-8")


def slots(page):
    return set(re.findall(r'data-info-slot="(\w+)"', re.sub(r"<script>.*?</script>", "", page, flags=re.S)))


def test_every_icon_has_wording():
    assert slots(PAGE_8000) <= set(info.INFO)


def test_main_page_has_its_icons():
    assert {"mode", "several", "source", "tag_rule", "tag_crf", "flags", "save", "export", "highlight"} == slots(PAGE_8000)
    for key in ("unclear_dates", "budget_band", "language"):
        assert f'"{key}"' in PAGE_8000


def test_page_carries_all_the_wording():
    for text in info.INFO.values():
        assert text in PAGE_8000


def test_popups_use_plain_text_only():
    assert "innerHTML" not in PAGE_8000 and "__INFO" not in PAGE_8000


def test_popup_works_on_hover_focus_and_tap():
    for event in ("mouseover", "focusin", "click", "keydown"):
        assert f'addEventListener("{event}"' in info.INFO_JS
