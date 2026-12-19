import subprocess
import sys

import pytest

from vidfit.encode import EncodeFailed, _run_pass, encode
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


def test_encode_always_muxes_mp4_even_when_dst_has_another_suffix(sample_video, tmp_path):
    # Regression: run_job always names the destination .mp4 (job.py), but
    # encode() itself must not silently let ffmpeg guess a different
    # container from dst's extension.
    dst = tmp_path / "out.webm"
    encode(sample_video, dst, EncodePlan(160, 120, 30, 200, 96))
    # MP4's "ftyp" box always appears a few bytes into the file.
    assert b"ftyp" in dst.read_bytes()[:32]


@pytest.mark.timeout(5)
def test_run_pass_does_not_deadlock_on_large_stderr():
    # A subprocess that writes far more than a pipe buffer (~64KB) to
    # stderr before any stdout, while _run_pass is still reading stdout:
    # if stderr is read only after stdout reaches EOF, this hangs forever
    # (the child blocks writing stderr, the parent blocks reading stdout).
    args = [
        sys.executable,
        "-c",
        "import sys; sys.stderr.write('e' * 300_000); "
        "sys.stdout.write('out_time_ms=0\\n'); sys.stdout.flush()",
    ]
    _run_pass(args, 1.0, (0.0, 1.0), None)


def test_run_pass_does_not_read_from_the_controlling_terminal(monkeypatch, tmp_path):
    captured = {}
    real_popen = subprocess.Popen

    def spy_popen(args, **kwargs):
        captured.update(kwargs)
        return real_popen(args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy_popen)
    _run_pass([sys.executable, "-c", "print('out_time_ms=0')"], 1.0, (0.0, 1.0), None)
    assert captured.get("stdin") == subprocess.DEVNULL


def test_encode_calls_on_process_with_each_pass_popen_handle(sample_video, tmp_path):
    seen = []
    encode(
        sample_video,
        tmp_path / "out.mp4",
        EncodePlan(160, 120, 30, 200, 96),
        on_process=seen.append,
    )
    assert len(seen) == 2  # one Popen per ffmpeg pass
    assert all(hasattr(p, "terminate") for p in seen)


def test_run_pass_decodes_output_as_utf8_regardless_of_locale(monkeypatch):
    # ffmpeg/ffprobe always emit UTF-8. Without `encoding="utf-8"` pinned
    # explicitly, Python decodes with the OS's locale/codepage instead —
    # cp1252 on a default Windows build — and a non-ASCII filename in the
    # ffmpeg/ffprobe output raises UnicodeDecodeError.
    captured = {}
    real_popen = subprocess.Popen

    def spy_popen(args, **kwargs):
        captured.update(kwargs)
        return real_popen(args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy_popen)
    _run_pass([sys.executable, "-c", "print('out_time_ms=0')"], 1.0, (0.0, 1.0), None)
    assert captured.get("encoding") == "utf-8"
