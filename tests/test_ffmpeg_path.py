import pytest

from vidfit.ffmpeg_path import FfmpegMissing, find_tool


def test_find_tool_prefers_bundled_dir(tmp_path):
    bundled = tmp_path / "ffmpeg"
    bundled.touch(mode=0o755)
    assert find_tool("ffmpeg", search_path=[tmp_path]) == bundled


def test_find_tool_falls_back_to_system_path():
    assert find_tool("ffprobe").exists()


def test_find_tool_raises_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FfmpegMissing) as exc:
        find_tool("ffmpeg", search_path=[tmp_path])
    assert "ffmpeg" in str(exc.value)
