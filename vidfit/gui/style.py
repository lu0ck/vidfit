"""Shared colors and stylesheet for every window/dialog in the app."""

from __future__ import annotations

from PySide6.QtGui import QColor

ACCENT = "#d6283d"
ACCENT_HOVER = "#e8465a"
ACCENT_GHOST_BG = "rgba(214, 40, 61, 0.12)"
ACCENT_GHOST_BG_HOVER = "rgba(214, 40, 61, 0.22)"
BACKGROUND = "#121318"
SURFACE = "#1b1d24"
SURFACE_RAISED = "#23262f"
BORDER = "#2e3140"
TEXT = "#eef0f5"
TEXT_MUTED = "#888c9e"
MONO_FONT = "'JetBrains Mono', 'SF Mono', Consolas, monospace"

DONE_COLOR = QColor("#45cf7c")
SKIP_COLOR = QColor(TEXT_MUTED)
FAIL_COLOR = QColor("#f1556c")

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
    font-size: 19px;
    font-weight: 700;
    letter-spacing: 0.2px;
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
    background: {SURFACE_RAISED};
    color: {TEXT};
}}
QLineEdit {{
    background: {SURFACE_RAISED};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
}}
QSpinBox {{
    background: {SURFACE_RAISED};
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
/* Secondary actions (reveal a folder, clear the history, open settings):
   a quieter, outlined treatment so they read as lesser actions than the
   app's one or two primary buttons ("Comprimir", "Baixar"), instead of
   every button on screen competing at the same solid-red weight. */
QPushButton[variant="ghost"] {{
    background: {ACCENT_GHOST_BG};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 9px 22px;
    font-weight: 600;
}}
QPushButton[variant="ghost"]:hover {{
    background: {ACCENT_GHOST_BG_HOVER};
    border-color: {ACCENT};
}}
QPushButton[variant="ghost"]:disabled {{
    background: transparent;
    color: {TEXT_MUTED};
    border-color: {BORDER};
}}
QCheckBox {{
    spacing: 8px;
}}
"""
