"""Settings dialog: download folder picker and Firefox cookies checkbox."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from vidfit.gui.main_window import STYLESHEET
from vidfit.settings import AppSettings


class SettingsDialog(QDialog):
    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Configurações")
        self.setStyleSheet(STYLESHEET)

        self.folder_label = QLabel(str(self.settings.download_dir))
        self.folder_label.setWordWrap(True)
        self.choose_folder_button = QPushButton("Escolher pasta")
        self.choose_folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_folder_button.clicked.connect(self._choose_folder)

        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder_label, stretch=1)
        folder_row.addWidget(self.choose_folder_button)

        self.cookies_checkbox = QCheckBox("Usar cookies do Firefox para baixar conteúdo que exige login")
        self.cookies_checkbox.setChecked(self.settings.use_firefox_cookies)
        self.cookies_checkbox.toggled.connect(self._on_cookies_toggled)

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)
        layout.addWidget(QLabel("Pasta de download:"))
        layout.addLayout(folder_row)
        layout.addWidget(self.cookies_checkbox)
        self.setLayout(layout)

    def _choose_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Escolher pasta de download", str(self.settings.download_dir))
        if chosen:
            self.settings.download_dir = Path(chosen)
            self.folder_label.setText(chosen)

    def _on_cookies_toggled(self, checked: bool) -> None:
        self.settings.use_firefox_cookies = checked
