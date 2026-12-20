from vidfit.download_job import DownloadJobResult
from vidfit.gui.download_worker import DownloadWorker
from vidfit.job import JobStatus


def test_download_worker_emits_progress_and_result(qtbot, monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr(
        "vidfit.gui.download_worker.run_download_job",
        lambda *a, **k: DownloadJobResult(JobStatus.DONE, "u", sample_video, 1, "ok"),
    )
    worker = DownloadWorker("https://x", tmp_path, 20_000_000, use_cookies=False)
    with qtbot.waitSignal(worker.done, timeout=5_000) as blocker:
        worker.run()
    assert blocker.args[0].status is JobStatus.DONE


def test_download_worker_cancel_sets_cancel_check_true(monkeypatch, tmp_path):
    captured = {}

    def fake_run_download_job(url, dest, limit, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        captured["cancel_check"] = cancel_check
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_run_download_job)
    worker = DownloadWorker("https://x", tmp_path, 20_000_000, use_cookies=False)
    worker.cancel()
    worker.run()
    assert captured["cancel_check"]() is True


def test_download_worker_reports_failed_instead_of_hanging_on_an_unexpected_error(
    qtbot, monkeypatch, tmp_path
):
    def fake_run_download_job(*args, **kwargs):
        raise KeyError("path")  # the exact bug this test pins: an uncaught error

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_run_download_job)
    worker = DownloadWorker("https://x", tmp_path, 20_000_000, use_cookies=False)
    with qtbot.waitSignal(worker.all_done, timeout=5_000):
        with qtbot.waitSignal(worker.done, timeout=5_000) as blocker:
            worker.run()
    assert blocker.args[0].status is JobStatus.FAILED
