"""Shared colors and stylesheet for every window/dialog in the app."""

from __future__ import annotations

from PySide6.QtGui import QColor

ACCENT = "#d6283d"
ACCENT_HOVER = "#e8465a"
BACKGROUND = "#1b1d23"
SURFACE = "#24262e"
BORDER = "#363946"
TEXT = "#e8e9ed"
TEXT_MUTED = "#8c8fa0"

DONE_COLOR = QColor("#4cd97b")
SKIP_COLOR = QColor(TEXT_MUTED)
FAIL_COLOR = QColor("#ff6b6b")

STYLESHEET = f"""
QWidget {{
    background: {BACKGROUND};
    color: {TEXT};
    font-size: 13px;
}}
QLabel#dropHint {{
    color: {TEXT_MUTED};
    font-size: 13px;
}}
QLabel#heading {{
    color: {TEXT};
    font-size: 18px;
    font-weight: 600;
}}
QListWidget {{
    background: {SURFACE};
    border: 2px dashed {BORDER};
    border-radius: 10px;
    padding: 10px;
    outline: none;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-radius: 6px;
    margin: 2px 0px;
}}
QListWidget::item:selected {{
    background: {BORDER};
    color: {TEXT};
}}
QLineEdit {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
}}
QSpinBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 8px;
    min-width: 70px;
}}
QPushButton {{
    background: {ACCENT};
    color: white;
    border: none;
    border-radius: 8px;
    padding: 9px 22px;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton:disabled {{
    background: {BORDER};
    color: {TEXT_MUTED};
}}
QCheckBox {{
    spacing: 8px;
}}
"""
