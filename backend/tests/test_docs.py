"""Dokumen yang dibaca pemilik: tabel Markdown tidak boleh rusak (issue #101)."""

from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_daftar_uji_rows_are_whole():
    lines = (DOCS / "daftar-uji-rilis.md").read_text(encoding="utf-8").splitlines()
    rows = [ln for ln in lines if ln.startswith("|")]
    assert rows, "tabel daftar uji tidak ditemukan"
    for ln in rows:
        assert ln.rstrip().endswith("|"), f"baris tabel terpotong: {ln[:80]}"
    # baris setelah baris tabel yang terpotong tidak berawalan "|"; tiap nomor harus satu baris utuh
    numbers = [ln.split("|")[1].strip() for ln in rows if ln.split("|")[1].strip().isdigit()]
    assert numbers == [str(n) for n in range(1, len(numbers) + 1)]
