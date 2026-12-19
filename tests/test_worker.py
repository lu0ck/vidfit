import threading
import time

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


def test_worker_cancel_stops_the_queue_before_the_next_file(qtbot, big_video, sample_video):
    # big_video (5s, 640x480, preset slow) takes long enough to encode
    # that cancelling mid-pass-1 is reliably observable: wait until the
    # ffmpeg process actually starts, then cancel.
    worker = CompressWorker([big_video, sample_video], 300_000)
    seen_indices = []
    worker.job_done.connect(lambda i, r: seen_indices.append(i))

    def cancel_once_started():
        for _ in range(500):
            if worker._current_process is not None:
                break
            time.sleep(0.01)
        worker.cancel()

    canceller = threading.Thread(target=cancel_once_started)
    canceller.start()
    with qtbot.waitSignal(worker.all_done, timeout=120_000):
        worker.run()
    canceller.join()

    # sample_video (index 1) must never have been reached
    assert 1 not in seen_indices
