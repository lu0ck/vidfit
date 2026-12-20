from PySide6.QtCore import QSettings

from vidfit.gui.settings_dialog import SettingsDialog
from vidfit.settings import AppSettings


def test_dialog_shows_the_current_download_dir(qtbot, tmp_path):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    settings.download_dir = tmp_path
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert str(tmp_path) in dialog.folder_label.text()


def test_cookies_checkbox_reflects_and_updates_the_setting(qtbot, tmp_path):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert dialog.cookies_checkbox.isChecked() is True
    dialog.cookies_checkbox.setChecked(False)
    assert settings.use_firefox_cookies is False


def test_choosing_a_folder_updates_the_setting(qtbot, tmp_path, monkeypatch):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    new_dir = tmp_path / "outra_pasta"
    new_dir.mkdir()
    monkeypatch.setattr(
        "vidfit.gui.settings_dialog.QFileDialog.getExistingDirectory",
        lambda *a, **k: str(new_dir),
    )
    dialog.choose_folder_button.click()
    assert settings.download_dir == new_dir
