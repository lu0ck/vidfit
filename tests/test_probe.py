import json
import subprocess
from pathlib import Path

import pytest

from vidfit.probe import NotAVideo, _rotated_dimensions, probe


def test_probe_reads_streams(sample_video):
    info = probe(sample_video)
    assert (info.width, info.height) == (320, 240)
    assert info.fps == pytest.approx(30.0)
    assert info.duration == pytest.approx(2.0, abs=0.1)
    assert info.has_audio is True
    assert info.size_bytes == sample_video.stat().st_size


def test_probe_detects_missing_audio(silent_video):
    assert probe(silent_video).has_audio is False


def test_probe_rejects_non_video(not_a_video):
    with pytest.raises(NotAVideo):
        probe(not_a_video)


def test_probe_rejects_zero_duration(tmp_path, make_video):
    with pytest.raises(NotAVideo):
        probe(make_video(tmp_path, duration=0))


def test_probe_rejects_a_jpeg_image(jpeg_image):
    # ffprobe happily reports a JPEG as one "video" stream with a tiny
    # duration; without a container/attached-picture check, probe() would
    # accept it and run_job would report a bogus "already small" success.
    with pytest.raises(NotAVideo):
        probe(jpeg_image)


def test_probe_rejects_a_png_image(png_image):
    with pytest.raises(NotAVideo):
        probe(png_image)


# --- rotation: a rotated phone clip's coded width/height is landscape, but
# the player (and ffmpeg's own -autorotate) displays it rotated — portrait.
# plan.py must see the displayed (rotation-corrected) dimensions, or it
# scales to the wrong aspect ratio and the output looks squashed.


def test_rotated_dimensions_swaps_for_a_90_degree_tag():
    assert _rotated_dimensions({"tags": {"rotate": "90"}}, 1920, 1080) == (1080, 1920)


def test_rotated_dimensions_swaps_for_a_270_degree_tag():
    assert _rotated_dimensions({"tags": {"rotate": "270"}}, 1920, 1080) == (1080, 1920)


def test_rotated_dimensions_keeps_for_a_180_degree_tag():
    assert _rotated_dimensions({"tags": {"rotate": "180"}}, 1920, 1080) == (1920, 1080)


def test_rotated_dimensions_swaps_for_a_display_matrix_side_data():
    stream = {"side_data_list": [{"side_data_type": "Display Matrix", "rotation": -90.0}]}
    assert _rotated_dimensions(stream, 1920, 1080) == (1080, 1920)


def test_rotated_dimensions_keeps_when_there_is_no_rotation_info():
    assert _rotated_dimensions({}, 1920, 1080) == (1920, 1080)


def test_probe_applies_rotation_from_a_real_phone_style_ffprobe_report(monkeypatch, tmp_path):
    # A canned ffprobe JSON shaped like a real rotated phone clip (coded
    # 1920x1080, tagged rotate=90), without needing a file that actually
    # reproduces this metadata through this machine's ffmpeg build.
    canned_json = json.dumps(
        {
            "format": {"duration": "3.0"},
            "streams": [
                {
                    "codec_type": "video",
                    "width": 1920,
                    "height": 1080,
                    "r_frame_rate": "30/1",
                    "tags": {"rotate": "90"},
                }
            ],
        }
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(args=[], returncode=0, stdout=canned_json, stderr=""),
    )
    fake_file = tmp_path / "whatever.mp4"
    fake_file.touch()
    info = probe(fake_file)
    assert (info.width, info.height) == (1080, 1920)
