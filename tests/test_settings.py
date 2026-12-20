from PySide6.QtCore import QSettings

from vidfit.settings import AppSettings, default_download_dir


def test_default_download_dir_is_a_real_existing_directory():
    assert default_download_dir().is_dir()


def test_app_settings_defaults_before_anything_is_saved(tmp_path):
    backing = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    assert settings.download_dir == default_download_dir()
    assert settings.use_firefox_cookies is True


def test_app_settings_persists_across_instances(tmp_path):
    path = str(tmp_path / "settings.ini")
    AppSettings(QSettings(path, QSettings.Format.IniFormat)).download_dir = tmp_path
    AppSettings(QSettings(path, QSettings.Format.IniFormat)).use_firefox_cookies = False

    reloaded = AppSettings(QSettings(path, QSettings.Format.IniFormat))
    assert reloaded.download_dir == tmp_path
    assert reloaded.use_firefox_cookies is False
