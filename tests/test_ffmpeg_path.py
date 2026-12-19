import sys

import pytest

from vidfit.ffmpeg_path import FfmpegMissing, find_tool


def test_find_tool_prefers_bundled_dir(tmp_path):
    # Mirrors find_tool's own platform-dependent exe name — on Windows it
    # looks for "ffmpeg.exe", so a file literally named "ffmpeg" there
    # would (correctly) be skipped in favor of PATH, which isn't what
    # this test means to exercise.
    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    bundled = tmp_path / exe_name
    bundled.touch(mode=0o755)
    assert find_tool("ffmpeg", search_path=[tmp_path]) == bundled


def test_find_tool_falls_back_to_system_path():
    assert find_tool("ffprobe").exists()


def test_find_tool_raises_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FfmpegMissing) as exc:
        find_tool("ffmpeg", search_path=[tmp_path])
    assert "ffmpeg" in str(exc.value)
