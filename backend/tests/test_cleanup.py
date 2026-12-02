import json

from clipper.cleanup import clean, list_projects, usage


def make_project(data, name, clip_bytes=1000, source_bytes=5000):
    proj = data / "projects" / name
    (proj / "clips").mkdir(parents=True)
    (proj / "project.json").write_text(json.dumps({"id": name}))
    (proj / "source.mp4").write_bytes(b"s" * source_bytes)
    (proj / "transcript.json").write_text("{}")
    (proj / "candidates.json").write_text("[]")
    (proj / "clips" / "clip01.mp4").write_bytes(b"c" * clip_bytes)
    (proj / "clips" / "clip01.json").write_text("{}")
    return proj


def setup(tmp_path):
    (tmp_path / "settings.json").write_text('{"api_keys": {"anthropic": "k"}}')
    (tmp_path / "models" / "whisper").mkdir(parents=True)
    (tmp_path / "models" / "whisper" / "m.bin").write_bytes(b"m" * 3000)
    (tmp_path / "bench.wav").write_bytes(b"w" * 500)
    return [make_project(tmp_path, "a"), make_project(tmp_path, "b")]


def test_usage_splits_clips_source_other(tmp_path):
    setup(tmp_path)
    u = usage(tmp_path)
    assert [r.name for r in u] == ["a", "b"]
    assert u[0].clips >= 1000 and u[0].source == 5000 and u[0].other < 200


def test_clean_clips_keeps_source_transcript_and_protected_files(tmp_path):
    a, b = setup(tmp_path)
    freed = clean(tmp_path, "clips")
    assert freed >= 2000 + 500
    for proj in (a, b):
        assert not (proj / "clips").exists()
        assert (proj / "source.mp4").exists() and (proj / "transcript.json").exists()
        assert (proj / "candidates.json").exists()
    assert (tmp_path / "settings.json").exists() and (tmp_path / "models" / "whisper" / "m.bin").exists()
    assert not (tmp_path / "bench.wav").exists()


def test_clean_old_keeps_latest_and_all_removes_projects_only(tmp_path):
    a, b = setup(tmp_path)
    clean(tmp_path, "old")
    assert not a.exists() and b.exists()
    clean(tmp_path, "all")
    assert list_projects(tmp_path) == []
    assert (tmp_path / "settings.json").exists() and (tmp_path / "models" / "whisper" / "m.bin").exists()


def test_clean_rejects_unknown_mode(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        clean(tmp_path, "everything")
