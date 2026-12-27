import threading
import time

from vidfit import job as job_module
from vidfit.job import JobStatus, output_path_for, run_job


def test_output_path_uses_limit_in_the_name(tmp_path):
    src = tmp_path / "Video by linaalves [DhBjmTABaZ-].mp4"
    assert (
        output_path_for(src, 20_000_000).name
        == "Video by linaalves [DhBjmTABaZ-] (20MB).mp4"
    )


def test_output_path_does_not_overwrite(tmp_path):
    src = tmp_path / "clipe.mp4"
    (tmp_path / "clipe (20MB).mp4").touch()
    assert output_path_for(src, 20_000_000).name == "clipe (20MB) 2.mp4"


def test_output_path_is_always_mp4_even_for_non_mp4_sources(tmp_path):
    src = tmp_path / "clipe.webm"
    assert output_path_for(src, 20_000_000).name == "clipe (20MB).mp4"


def test_run_job_never_encodes_two_files_at_once(tmp_path, monkeypatch):
    # Concurrent downloads each run their own compress phase on their own
    # thread — ffmpeg's two-pass libx264 encode defaults to using every
    # CPU core on its own, so letting more than one run at the same time
    # can pin the whole machine instead of just this app. encode() itself
    # stays single-threaded; run_job is what every caller goes through.
    limit = 1_000
    srcs = []
    for name in ("a.mp4", "b.mp4"):
        src = tmp_path / name
        src.write_bytes(b"x" * 2_000)
        srcs.append(src)

    active = 0
    peak = 0
    lock = threading.Lock()

    def fake_encode(src, dst, plan, *, on_progress=None, on_process=None):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        dst.write_bytes(b"y" * 10)
        with lock:
            active -= 1

    monkeypatch.setattr(job_module, "probe", lambda path: object())
    monkeypatch.setattr(job_module, "build_plan", lambda info, limit_bytes, *, fill: object())
    monkeypatch.setattr(job_module, "encode", fake_encode)

    threads = [threading.Thread(target=run_job, args=(src, limit)) for src in srcs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert peak == 1


def test_run_job_compresses_under_the_limit(big_video, tmp_path):
    result = run_job(big_video, 300_000)
    assert result.status is JobStatus.DONE
    assert result.size_bytes <= 300_000
    assert result.output.exists()


def test_run_job_keeps_the_original_untouched(big_video):
    before = big_video.read_bytes()
    run_job(big_video, 300_000)
    assert big_video.read_bytes() == before


def test_run_job_skips_file_already_under_limit(sample_video):
    result = run_job(sample_video, 100_000_000)
    assert result.status is JobStatus.SKIPPED_ALREADY_SMALL
    assert result.output is None


def test_run_job_forwards_on_process_to_encode(big_video):
    seen = []
    run_job(big_video, 300_000, on_process=seen.append)
    assert len(seen) == 2  # one Popen per ffmpeg pass


def test_run_job_outputs_mp4_for_a_webm_source(webm_video):
    result = run_job(webm_video, 300_000)
    assert result.status is JobStatus.DONE
    assert result.output.suffix == ".mp4"


def test_run_job_handles_source_with_bracketed_unicode_name(tmp_path, big_video):
    src = big_video.rename(big_video.with_name("Vídeo by miroxdd [DhCv5t-ovpf].mp4"))
    assert run_job(src, 300_000).status is JobStatus.DONE


def test_run_job_fails_cleanly_on_non_video(not_a_video):
    result = run_job(not_a_video, 20_000_000)
    assert result.status is JobStatus.FAILED
    assert result.output is None
    assert result.message


def test_run_job_retries_then_fails_when_output_stays_over_limit(
    big_video, monkeypatch
):
    calls = []

    def fake_encode(src, dst, plan, on_progress=None, on_process=None):
        calls.append(plan.video_kbps)
        dst.write_bytes(b"x" * 500_000)

    monkeypatch.setattr("vidfit.job.encode", fake_encode)
    result = run_job(big_video, 300_000)
    assert len(calls) == 2 and calls[1] < calls[0]
    assert result.status is JobStatus.FAILED
    assert result.output is None
    assert list(big_video.parent.glob("* (*MB)*.mp4")) == []
