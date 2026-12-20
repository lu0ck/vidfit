import sys


def _selftest_yt_dlp() -> int:
    """Imports yt-dlp and a couple of its per-site extractors — run by CI
    against the packaged executable, to catch a PyInstaller build that
    dropped extractor modules (ModuleNotFoundError at runtime) before it
    ships, without needing a real network download."""
    try:
        import yt_dlp  # noqa: F401
        from yt_dlp.extractor.youtube import YoutubeIE  # noqa: F401
        from yt_dlp.extractor.generic import GenericIE  # noqa: F401
    except ImportError as exc:
        print(f"yt-dlp selftest FAILED: {exc}")
        return 1
    print("yt-dlp selftest OK")
    return 0


def main() -> int:
    if "--selftest-yt-dlp" in sys.argv:
        return _selftest_yt_dlp()

    from PySide6.QtWidgets import QApplication

    from vidfit.gui.main_window import MainWindow

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
