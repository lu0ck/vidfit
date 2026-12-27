from pathlib import Path

import pytest

from vidfit.download_job import DownloadJobResult
from vidfit.ffmpeg_path import FfmpegMissing
from vidfit.gui.main_window import MainWindow
from vidfit.job import JobResult, JobStatus


def test_compress_button_updates_rows(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    with qtbot.waitSignal(w.finished, timeout=120_000):
        w.compress_button.click()
    assert "MB" in w.file_list.item(0).text()
    assert w.compress_button.isEnabled() is True


def test_progress_updates_show_a_percentage(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w._pending_map = [0]  # as _start_compress would set it for an active run
    w._on_progress(0, 0.42)
    assert "42%" in w.file_list.item(0).text()


def test_second_click_does_not_reprocess_already_finished_files(qtbot, big_video):
    # A small limit forces an actual DONE compression (not a skip), so a
    # re-run would be observable as a second "(0MB)"-suffixed output file
    # and a changed row text (output_path_for adds a " 2" counter).
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.limit_spin.setValue(1)  # 1_000_000 bytes

    with qtbot.waitSignal(w.finished, timeout=30_000):
        w.compress_button.click()
    first_text = w.file_list.item(0).text()
    outputs_after_first = list(big_video.parent.glob("* (*MB)*.mp4"))

    with qtbot.waitSignal(w.finished, timeout=30_000):
        w.compress_button.click()
    assert w.file_list.item(0).text() == first_text
    assert list(big_video.parent.glob("* (*MB)*.mp4")) == outputs_after_first


@pytest.mark.timeout(30)
def test_closing_the_window_during_compress_does_not_leave_a_running_thread(
    qtbot, big_video
):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.compress_button.click()

    for _ in range(500):
        if w._thread is not None and w._thread.isRunning():
            break
        qtbot.wait(10)

    w.close()
    assert w._thread is None or not w._thread.isRunning()


def test_window_accepts_dropped_files(qtbot, sample_video, not_a_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([sample_video, not_a_video])
    assert w.queue == [sample_video, not_a_video]
    assert w.file_list.count() == 2


def test_window_ignores_directories_and_duplicates(qtbot, sample_video, tmp_path):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([sample_video, tmp_path, sample_video])
    assert w.queue == [sample_video]


def test_limit_defaults_to_20_mb(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    assert w.limit_bytes() == 20_000_000


def test_limit_spinbox_changes_the_limit(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.limit_spin.setValue(8)
    assert w.limit_bytes() == 8_000_000


def test_window_reports_missing_ffmpeg_instead_of_crashing(qtbot, monkeypatch):
    monkeypatch.setattr(
        "vidfit.gui.main_window.find_tool",
        lambda *a, **k: (_ for _ in ()).throw(FfmpegMissing("ffmpeg")),
    )
    w = MainWindow()
    qtbot.addWidget(w)
    assert w.compress_button.isEnabled() is False
    assert "ffmpeg" in w.status_label.text()


# --- a file that was already under the limit gets skipped (no output is
# made — compressing it further would be pointless), which is correct, but
# the status line it got looked identical in weight to a real error. These
# pin a distinct color per outcome, and a one-line summary once the whole
# queue finishes, so "nothing happened" (skip) reads differently from "it
# broke" (failure) at a glance.


def test_a_skipped_file_is_colored_differently_from_a_failed_one(
    qtbot, sample_video, not_a_video
):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([sample_video, not_a_video])
    with qtbot.waitSignal(w.finished, timeout=30_000):
        w.compress_button.click()

    skipped_color = w.file_list.item(0).foreground().color()
    failed_color = w.file_list.item(1).foreground().color()
    assert skipped_color != failed_color


def test_a_done_file_is_colored_differently_from_a_skipped_one(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.limit_spin.setValue(1)  # forces a real compression, not a skip
    with qtbot.waitSignal(w.finished, timeout=30_000):
        w.compress_button.click()

    done_color = w.file_list.item(0).foreground().color()
    from vidfit.gui.main_window import SKIP_COLOR

    assert done_color != SKIP_COLOR


def test_all_done_shows_a_one_line_summary(qtbot, sample_video, not_a_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([sample_video, not_a_video])
    with qtbot.waitSignal(w.finished, timeout=30_000):
        w.compress_button.click()

    summary = w.status_label.text()
    assert "1" in summary and "falh" in summary.lower()


# --- link download: a new field + button that downloads (yt-dlp) and, if
# needed, chains into the same compression pipeline — sharing the busy
# state with the drag-and-drop flow so the two never run at once.


def test_download_button_disabled_while_compress_is_running(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.compress_button.click()
    assert w.download_button.isEnabled() is False
    w.close()  # cancels the compress run so no thread outlives the test


def test_compress_button_disabled_while_download_is_running(qtbot, monkeypatch, tmp_path):
    def fake_run(self):
        import time

        while not self._cancel_requested:
            time.sleep(0.01)
        self.all_done.emit()

    monkeypatch.setattr("vidfit.gui.download_worker.DownloadWorker.run", fake_run)
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    w.download_button.click()
    assert w.compress_button.isEnabled() is False
    w.close()  # cancels the download so the test doesn't hang


# A fake run_download_job (not DownloadWorker.run itself, which PySide6
# can't deliver cross-thread signals to correctly once it's monkeypatched
# post-hoc — every worker ends up serialized onto one real OS thread
# no matter how many QThreads are started) that blocks until cancelled,
# tracking which URLs actually started.
def _blocking_job(starts):
    def fake_job(url, dest_dir, limit_bytes, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        import time

        starts.append(url)
        while not cancel_check():
            time.sleep(0.01)
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")

    return fake_job


def test_two_downloads_can_run_at_the_same_time(qtbot, monkeypatch):
    starts = []
    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", _blocking_job(starts))
    w = MainWindow()
    qtbot.addWidget(w)

    w.link_input.setText("https://example.com/a")
    w.download_button.click()
    w.link_input.setText("https://example.com/b")
    w.download_button.click()

    try:
        qtbot.waitUntil(lambda: sorted(starts) == ["https://example.com/a", "https://example.com/b"], timeout=2000)
        # Starting a second download doesn't block the button for a third one.
        assert w.download_button.isEnabled() is True
    finally:
        w.close()  # cancels both downloads so no thread outlives the test


def test_downloads_beyond_the_concurrency_cap_are_queued(qtbot, monkeypatch):
    starts = []
    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", _blocking_job(starts))
    w = MainWindow()
    qtbot.addWidget(w)

    for i in range(MainWindow.MAX_CONCURRENT_DOWNLOADS + 1):
        w.link_input.setText(f"https://example.com/{i}")
        w.download_button.click()

    try:
        qtbot.waitUntil(lambda: len(starts) == MainWindow.MAX_CONCURRENT_DOWNLOADS, timeout=2000)
        last_item_text = w.file_list.item(w.file_list.count() - 1).text()
        assert "na fila" in last_item_text
    finally:
        w.close()  # cancels every running download so no thread outlives the test


def test_a_queued_download_starts_once_a_running_one_finishes(qtbot, monkeypatch):
    import threading
    import time

    finish_me = "https://example.com/finish-me"
    queued_url = "https://example.com/queued"
    starts = []
    finish_now = threading.Event()

    def fake_job(url, dest_dir, limit_bytes, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        starts.append(url)
        if url == finish_me:
            finish_now.wait(timeout=5)
            return DownloadJobResult(JobStatus.SKIPPED_ALREADY_SMALL, url, None, 0, "ok")
        while not cancel_check():
            time.sleep(0.01)
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_job)
    w = MainWindow()
    qtbot.addWidget(w)

    urls = [f"https://example.com/{i}" for i in range(MainWindow.MAX_CONCURRENT_DOWNLOADS)]
    urls[0] = finish_me
    for url in urls:
        w.link_input.setText(url)
        w.download_button.click()
    w.link_input.setText(queued_url)
    w.download_button.click()

    try:
        qtbot.waitUntil(lambda: len(starts) == len(urls), timeout=2000)
        assert queued_url not in starts
        finish_now.set()  # let the running job finish normally
        qtbot.waitUntil(lambda: queued_url in starts, timeout=2000)
    finally:
        w.close()  # cancels every still-running download so no thread outlives the test


def test_closing_the_window_cancels_every_active_download(qtbot, monkeypatch):
    import time

    cancelled = []

    def fake_job(url, dest_dir, limit_bytes, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        while not cancel_check():
            time.sleep(0.01)
        cancelled.append(url)
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_job)
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/a")
    w.download_button.click()
    w.link_input.setText("https://example.com/b")
    w.download_button.click()
    qtbot.wait(200)

    w.close()
    qtbot.waitUntil(lambda: sorted(cancelled) == ["https://example.com/a", "https://example.com/b"], timeout=2000)


def test_a_successful_download_appears_in_the_file_list(qtbot, monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr(
        "vidfit.gui.download_worker.run_download_job",
        lambda *a, **k: DownloadJobResult(
            JobStatus.SKIPPED_ALREADY_SMALL, "u", sample_video, sample_video.stat().st_size, "baixado"
        ),
    )
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    with qtbot.waitSignal(w.finished, timeout=5_000):
        w.download_button.click()
    assert sample_video.name in w.file_list.item(w.file_list.count() - 1).text()


def test_empty_link_does_not_start_a_download(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.download_button.click()
    assert w._busy is False


def test_invalid_link_fails_immediately_without_starting_a_worker(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("not a url")
    w.download_button.click()
    assert w._busy is False
    last_item = w.file_list.item(w.file_list.count() - 1)
    assert "inválido" in last_item.text()


def test_the_link_input_clears_as_soon_as_baixar_is_clicked(qtbot, monkeypatch):
    # Not after the download finishes: the whole point of letting several
    # downloads run at once is that the next link can be pasted in right
    # away, without waiting on the one just submitted.
    import time

    def fake_job(url, dest_dir, limit_bytes, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        while not cancel_check():
            time.sleep(0.01)
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_job)
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    w.download_button.click()

    try:
        assert w.link_input.text() == ""
    finally:
        w.close()  # cancels the still-running download so no thread outlives the test


def test_a_failed_download_gets_a_retry_button_that_tries_the_same_url_again(qtbot, monkeypatch):
    attempts = []

    def fake_job(url, dest_dir, limit_bytes, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        attempts.append(url)
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "deu ruim")

    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_job)
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    with qtbot.waitSignal(w.finished, timeout=5_000):
        w.download_button.click()

    assert attempts == ["https://example.com/x"]
    with qtbot.waitSignal(w.finished, timeout=5_000):
        _reveal_button(w, 0).click()

    assert attempts == ["https://example.com/x", "https://example.com/x"]
    assert "falhou" in w.file_list.item(0).text()


def test_settings_button_opens_the_settings_dialog(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr("vidfit.gui.main_window.SettingsDialog.exec", lambda self: opened.append(True))
    w = MainWindow()
    qtbot.addWidget(w)
    w.settings_button.click()
    assert opened == [True]


# --- a finished (compressed or downloaded) row gets a small button that
# opens its folder in the OS file manager, so using the result doesn't
# require hunting for it by hand afterwards.


def _reveal_button(w, index):
    from PySide6.QtWidgets import QPushButton

    row_widget = w.file_list.itemWidget(w.file_list.item(index))
    assert row_widget is not None, "expected a reveal-folder row widget on this item"
    return row_widget.findChild(QPushButton)


def test_a_compressed_file_gets_a_reveal_folder_button(qtbot, tmp_path, monkeypatch):
    src = tmp_path / "input.mp4"
    src.write_bytes(b"x")
    dst = tmp_path / "input (20MB).mp4"
    dst.write_bytes(b"y")

    opened = []
    monkeypatch.setattr("vidfit.gui.main_window.QDesktopServices.openUrl", lambda url: opened.append(url))

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.DONE, src, dst, 123, "comprimido com sucesso"))

    _reveal_button(w, 0).click()
    assert Path(opened[0].toLocalFile()) == dst.parent


def test_a_skipped_file_gets_a_reveal_folder_button_pointing_at_the_original(
    qtbot, tmp_path, monkeypatch
):
    src = tmp_path / "input.mp4"
    src.write_bytes(b"x")

    opened = []
    monkeypatch.setattr("vidfit.gui.main_window.QDesktopServices.openUrl", lambda url: opened.append(url))

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.SKIPPED_ALREADY_SMALL, src, None, None, "já está dentro do limite"))

    _reveal_button(w, 0).click()
    assert Path(opened[0].toLocalFile()) == src.parent


def test_a_failed_file_gets_no_reveal_folder_button(qtbot, tmp_path):
    src = tmp_path / "input.mp4"
    src.write_bytes(b"x")

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.FAILED, src, None, None, "deu ruim"))

    assert w.file_list.itemWidget(w.file_list.item(0)) is None


def test_a_downloaded_file_gets_a_reveal_folder_button(qtbot, tmp_path, monkeypatch):
    output = tmp_path / "video [id].mp4"
    output.write_bytes(b"x")

    opened = []
    monkeypatch.setattr("vidfit.gui.main_window.QDesktopServices.openUrl", lambda url: opened.append(url))

    w = MainWindow()
    qtbot.addWidget(w)
    w.queue.append(output)
    w.file_list.addItem("https://example.com/x — baixando 0%")
    w._apply_download_result(
        0, "https://example.com/x", DownloadJobResult(JobStatus.DONE, "https://example.com/x", output, 123, "ok")
    )

    _reveal_button(w, 0).click()
    assert Path(opened[0].toLocalFile()) == output.parent


def _reveal_label(w, index):
    from vidfit.gui.main_window import _ElidingLabel

    row_widget = w.file_list.itemWidget(w.file_list.item(index))
    assert row_widget is not None, "expected a reveal-folder row widget on this item"
    return row_widget.findChild(_ElidingLabel)


def test_a_long_file_name_is_elided_instead_of_widening_the_row(qtbot, tmp_path):
    long_name = "x" * 200 + ".mp4"
    src = tmp_path / long_name
    src.write_bytes(b"x")
    dst = tmp_path / f"{long_name} (20MB).mp4"
    dst.write_bytes(b"y")

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.DONE, src, dst, 123, "comprimido com sucesso"))

    label = _reveal_label(w, 0)
    displayed = label.text()
    full_text = f"✓ {long_name} — OK, 0.00 MB"
    assert len(displayed) < len(full_text), "a 200-char file name should be elided, not shown in full"
    assert label.toolTip() == full_text, "the full text should still be available on hover"


def test_reveal_row_never_needs_a_horizontal_scrollbar_once_shown(qtbot, tmp_path):
    # A row built against the viewport's pre-show width used to end up
    # wider than the real, post-show viewport (a vertical scrollbar and
    # other chrome only settle in once the window is actually shown),
    # permanently forcing a horizontal scrollbar just to reach the button.
    src = tmp_path / "input.mp4"
    src.write_bytes(b"x")
    dst = tmp_path / "input (20MB).mp4"
    dst.write_bytes(b"y")

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.DONE, src, dst, 123, "comprimido com sucesso"))

    w.show()
    qtbot.waitExposed(w)
    qtbot.wait(50)

    row = w.file_list.itemWidget(w.file_list.item(0))
    assert row.width() <= w.file_list.viewport().width()


def test_second_reveal_row_gets_the_same_height_as_the_first(qtbot, tmp_path):
    # A row widget is built with no parent yet, so its first height
    # measurement happens before it inherits the window's stylesheet —
    # the button's sizeHint() at that point is Qt's bare, unstyled
    # default, shorter than the real padded button. A first row got this
    # fixed for free (a later window resize re-measured it); a second
    # row with nothing to trigger a resize kept the too-small height,
    # squeezing its button's rounded corners and corrupting its paint.
    src1 = tmp_path / "a.mp4"
    src1.write_bytes(b"x")
    dst1 = tmp_path / "a (20MB).mp4"
    dst1.write_bytes(b"y")
    src2 = tmp_path / "b.mp4"
    src2.write_bytes(b"x")

    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([src1])
    w._pending_map = [0]
    w._on_job_done(0, JobResult(JobStatus.DONE, src1, dst1, 123, "comprimido com sucesso"))

    w.add_files([src2])
    w._pending_map = [1]
    w._on_job_done(0, JobResult(JobStatus.SKIPPED_ALREADY_SMALL, src2, src2, 456, "já estava pequeno"))

    row1 = w.file_list.itemWidget(w.file_list.item(0))
    row2 = w.file_list.itemWidget(w.file_list.item(1))
    assert row2.height() == row1.height()


def test_reveal_row_still_fits_once_more_rows_trigger_a_scrollbar(qtbot, tmp_path):
    # Adding enough rows to make a vertical scrollbar appear shrinks the
    # viewport's width without the window itself resizing — _FileList's
    # own resizeEvent never fires for that, only its viewport's does, so
    # an earlier row sized before the scrollbar appeared used to stay
    # wider than the now-narrower viewport.
    w = MainWindow()
    qtbot.addWidget(w)
    w.resize(640, 220)  # short enough that ~10 rows need a scrollbar
    w.show()
    qtbot.waitExposed(w)

    for i in range(10):
        src = tmp_path / f"video_{i}.mp4"
        src.write_bytes(b"x")
        dst = tmp_path / f"video_{i} (20MB).mp4"
        dst.write_bytes(b"y")
        w.add_files([src])
        w._pending_map = [i]
        w._on_job_done(0, JobResult(JobStatus.DONE, src, dst, 123, "comprimido com sucesso"))

    qtbot.wait(50)
    for i in range(10):
        row = w.file_list.itemWidget(w.file_list.item(i))
        assert row.width() <= w.file_list.viewport().width()


def test_clear_history_button_empties_the_list_and_the_queue(qtbot, sample_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([sample_video])
    assert w.file_list.count() == 1

    w.clear_button.click()

    assert w.file_list.count() == 0
    assert w.queue == []


def test_clear_history_button_is_disabled_while_compress_is_running(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.compress_button.click()
    assert w.clear_button.isEnabled() is False
    w.close()  # cancels the compress run so no thread outlives the test
