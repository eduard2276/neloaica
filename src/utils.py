"""Shared UI utilities."""

from PySide6.QtWidgets import QMessageBox

from src.i18n import tr
from src.styles import theme


def localize_message_box(box: QMessageBox) -> None:
    """Translate the standard buttons that are already on ``box``."""
    labels = {
        QMessageBox.StandardButton.Ok: tr("OK"),
        QMessageBox.StandardButton.Yes: tr("Yes"),
        QMessageBox.StandardButton.No: tr("No"),
        QMessageBox.StandardButton.Cancel: tr("Cancel"),
    }
    for standard, label in labels.items():
        button = box.button(standard)
        if button is not None:
            button.setText(label)


def show_warning(parent, title: str, text: str):
    """Show a styled warning message box."""
    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Warning)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    localize_message_box(msg)
    msg.setStyleSheet(theme.message_box_confirm())
    msg.exec()


def show_info(parent, title: str, text: str):
    """Show a styled information message box."""
    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Information)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    localize_message_box(msg)
    msg.setStyleSheet(theme.message_box_confirm())
    msg.exec()


def show_critical(parent, title: str, text: str):
    """Show a styled critical error message box."""
    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Critical)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    localize_message_box(msg)
    msg.setStyleSheet(theme.message_box_confirm())
    msg.exec()
