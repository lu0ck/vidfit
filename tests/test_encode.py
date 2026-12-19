import pytest

from vidfit.encode import EncodeFailed, encode
from vidfit.plan import EncodePlan
from vidfit.probe import probe


def test_encode_produces_playable_output(sample_video, tmp_path):
    dst = tmp_path / "out.mp4"
    encode(sample_video, dst, EncodePlan(160, 120, 30, 200, 96))
    info = probe(dst)
    assert (info.width, info.height) == (160, 120)
    assert info.has_audio is True


def test_encode_omits_audio_when_plan_has_none(silent_video, tmp_path):
    dst = tmp_path / "out.mp4"
    encode(silent_video, dst, EncodePlan(160, 120, 30, 200, 0))
    assert probe(dst).has_audio is False


def test_encode_reports_monotonic_progress(sample_video, tmp_path):
    seen = []
    encode(
        sample_video,
        tmp_path / "out.mp4",
        EncodePlan(160, 120, 30, 200, 96),
        on_progress=seen.append,
    )
    assert seen == sorted(seen)
    assert 0.0 <= seen[0] and seen[-1] == pytest.approx(1.0)


def test_encode_raises_on_ffmpeg_failure(not_a_video, tmp_path):
    with pytest.raises(EncodeFailed):
        encode(not_a_video, tmp_path / "out.mp4", EncodePlan(160, 120, 30, 200, 96))


def test_encode_leaves_no_passlog_behind(sample_video, tmp_path):
    encode(sample_video, tmp_path / "out.mp4", EncodePlan(160, 120, 30, 200, 96))
    assert list(tmp_path.glob("*.log")) == []
