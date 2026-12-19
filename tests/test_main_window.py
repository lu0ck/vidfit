from vidfit.ffmpeg_path import FfmpegMissing
from vidfit.gui.main_window import MainWindow


def test_compress_button_updates_rows(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    with qtbot.waitSignal(w.finished, timeout=120_000):
        w.compress_button.click()
    assert "MB" in w.file_list.item(0).text()
    assert w.compress_button.isEnabled() is True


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
