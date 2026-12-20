import pytest

from vidfit.download import DownloadFailed
from vidfit.download_job import run_download_job
from vidfit.job import JobStatus


def test_run_download_job_reports_failed_when_download_itself_fails(monkeypatch, tmp_path):
    def fake_download(*args, **kwargs):
        raise DownloadFailed("link inválido")

    monkeypatch.setattr("vidfit.download_job.download", fake_download)
    result = run_download_job("bad-url", tmp_path, 20_000_000, use_cookies=False)
    assert result.status is JobStatus.FAILED
    assert result.output is None


def test_run_download_job_reports_done_without_compressing_when_already_small(monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr("vidfit.download_job.download", lambda *a, **k: sample_video)
    result = run_download_job("https://example.com/x", tmp_path, 20_000_000, use_cookies=False)
    assert result.status is JobStatus.SKIPPED_ALREADY_SMALL
    assert result.output == sample_video
    assert result.size_bytes == sample_video.stat().st_size


def test_run_download_job_compresses_when_the_download_is_over_the_limit(monkeypatch, big_video, tmp_path):
    monkeypatch.setattr("vidfit.download_job.download", lambda *a, **k: big_video)
    result = run_download_job("https://example.com/x", tmp_path, 1_000_000, use_cookies=False)
    assert result.status is JobStatus.DONE
    assert result.size_bytes <= 1_000_000


def test_run_download_job_forwards_progress_across_both_phases(monkeypatch, big_video, tmp_path):
    seen = []

    def fake_download(url, dest, *, use_cookies, on_progress=None, cancel_check=None):
        if on_progress:
            on_progress(1.0)
        return big_video

    monkeypatch.setattr("vidfit.download_job.download", fake_download)
    run_download_job(
        "https://example.com/x",
        tmp_path,
        1_000_000,
        use_cookies=False,
        on_progress=lambda phase, fraction: seen.append((phase, fraction)),
    )
    assert seen[0] == ("baixando", pytest.approx(1.0))
    assert seen[-1][0] == "comprimindo"
    assert seen[-1][1] == pytest.approx(1.0)
