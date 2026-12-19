from vidfit.gui.worker import CompressWorker
from vidfit.job import JobStatus


def test_worker_emits_progress_and_result_per_file(qtbot, big_video, sample_video):
    worker = CompressWorker([big_video, sample_video], 300_000)
    with qtbot.waitSignal(worker.all_done, timeout=120_000):
        with qtbot.captureExceptions() as exceptions:
            results = []
            worker.job_done.connect(lambda i, r: results.append((i, r)))
            worker.run()
    assert exceptions == []
    assert [i for i, _ in results] == [0, 1]
    assert results[0][1].status is JobStatus.DONE
    assert results[1][1].status is JobStatus.SKIPPED_ALREADY_SMALL


def test_worker_continues_after_a_failing_file(qtbot, not_a_video, big_video):
    worker = CompressWorker([not_a_video, big_video], 300_000)
    statuses = []
    worker.job_done.connect(lambda i, r: statuses.append(r.status))
    with qtbot.waitSignal(worker.all_done, timeout=120_000):
        worker.run()
    assert statuses == [JobStatus.FAILED, JobStatus.DONE]
