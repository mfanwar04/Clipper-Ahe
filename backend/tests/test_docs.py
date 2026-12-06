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


def test_claude_md_index_points_to_existing_files_and_stays_short():
    """CLAUDE.md is an index (issue: keep it short); each docs/claude file it names must exist and be listed."""
    root = DOCS.parent
    core = (root / "CLAUDE.md").read_text(encoding="utf-8")
    listed = sorted(set(__import__("re").findall(r"`(docs/claude/[\w.-]+\.md)`", core)))
    actual = sorted(f"docs/claude/{p.name}" for p in (DOCS / "claude").glob("*.md"))
    assert listed == actual, "elke berkas docs/claude harus ada di indeks CLAUDE.md dan sebaliknya"
    assert len(core) < 8000, "CLAUDE.md harus ringkas: pindahkan detail ke docs/claude/"
