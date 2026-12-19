import pytest

from vidfit.probe import NotAVideo, probe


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
