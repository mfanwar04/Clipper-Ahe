"""Aturan tata letak web app yang pernah rusak (dibaca dari CSS sumber)."""
from pathlib import Path
import re

CSS = Path(__file__).resolve().parents[2] / "frontend" / "app" / "src" / "styles.css"


def test_queue_panel_never_covers_the_sidebar_menu():
    """#97: panel Antrian (kiri bawah) setinggi layar menutupi Beranda/Proyek/Pengaturan."""
    rule = re.search(r"^\.queue \{[^}]*\}", CSS.read_text(encoding="utf-8"), flags=re.M).group(0)
    m = re.search(r"max-height: max\((\d+)px, calc\(100vh - (\d+)px\)\)", rule)
    assert m, rule
    assert int(m.group(2)) >= 380  # menu + kaki sidebar +-370 px
