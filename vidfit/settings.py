"""Persisted app settings: download folder and Firefox-cookies toggle."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

_DOWNLOAD_DIR_KEY = "download_dir"
_USE_FIREFOX_COOKIES_KEY = "use_firefox_cookies"


def default_download_dir() -> Path:
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
    path = Path(location) if location else Path.home() / "Downloads"
    path.mkdir(parents=True, exist_ok=True)
    return path


class AppSettings:
    def __init__(self, backing: QSettings) -> None:
        self._backing = backing

    @property
    def download_dir(self) -> Path:
        stored = self._backing.value(_DOWNLOAD_DIR_KEY)
        return Path(stored) if stored else default_download_dir()

    @download_dir.setter
    def download_dir(self, value: Path) -> None:
        self._backing.setValue(_DOWNLOAD_DIR_KEY, str(value))

    @property
    def use_firefox_cookies(self) -> bool:
        stored = self._backing.value(_USE_FIREFOX_COOKIES_KEY)
        if stored is None:
            return True
        return str(stored).lower() == "true"

    @use_firefox_cookies.setter
    def use_firefox_cookies(self, value: bool) -> None:
        self._backing.setValue(_USE_FIREFOX_COOKIES_KEY, bool(value))
