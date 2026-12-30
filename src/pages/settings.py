"""Settings page."""

import logging
import re
from pathlib import Path

from PySide6.QtCore import QEvent, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src import __version__
from src.database.models import (
    get_language,
    get_receipt_number,
    get_tva,
    update_language,
    update_receipt_number,
    update_tva,
)
from src.i18n import current_language, tr
from src.services import create_backup
from src.services.updater import (
    ManualArchiveError,
    UpdateApplyError,
    UpdateChannel,
    UpdateInfo,
    UpdateOrchestrator,
    Version,
    inspect_manual_archive,
)
from src.styles.theme_manager import ThemeManager
from src.utils import localize_message_box
from src.widgets import NoScrollComboBox, UpdateCheckWorker, UpdateProgressDialog

logger = logging.getLogger(__name__)


class SettingsPage(QWidget):
    """Settings page content."""

    def __init__(self):
        super().__init__()
        self.theme = ThemeManager()
        # The orchestrator is built lazily so the network is never
        # touched until the user clicks "Check for updates". Tests
        # inject a fake via ``set_update_orchestrator_factory``.
        self._orchestrator_factory = _default_orchestrator_factory
        self._orchestrator = None
        self._check_worker = None
        self.init_ui()
        self.load_settings()
        self.set_editing(False)

    def init_ui(self):
        """Initialize the UI."""
        # Same structure as the receipt form: the content scrolls instead of
        # being squeezed when the window is small.
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        content_widget = QWidget()
        scroll_area.setWidget(content_widget)
        outer_layout.addWidget(scroll_area)

        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        title = QLabel(tr("Settings"))
        title.setStyleSheet(self.theme.page_title())
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(title)

        # Settings Group - single group for all settings
        settings_group = QGroupBox(tr("Application Settings"))
        settings_group.setStyleSheet(self.theme.groupbox() + self.theme.form_label())
        self._settings_group = settings_group
        settings_group.installEventFilter(self)
        self._quarter_widgets = []

        settings_form = QFormLayout()
        settings_form.setSpacing(15)
        settings_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # TVA input
        self.tva_input = QLineEdit()
        self.tva_input.setPlaceholderText(tr("e.g. 21.00"))
        self.tva_input.setStyleSheet(self.theme.line_edit())
        self._tva_updating = False
        self.tva_input.textChanged.connect(self.on_tva_text_changed)
        settings_form.addRow(tr("TVA (%):"), self._quarter_field(self.tva_input))

        # Receipt Number input
        self.receipt_number_input = QLineEdit()
        self.receipt_number_input.setPlaceholderText(tr("e.g. 1"))
        self.receipt_number_input.setStyleSheet(self.theme.line_edit())
        self._receipt_number_updating = False
        self.receipt_number_input.textChanged.connect(self.on_receipt_number_text_changed)
        settings_form.addRow(tr("Receipt Number:"), self._quarter_field(self.receipt_number_input))

        # Display names stay English / Română so either language can be recognized.
        self.language_combo = NoScrollComboBox()
        self.language_combo.setStyleSheet(self.theme.combobox())
        self.language_combo.addItem("English", "en")
        self.language_combo.addItem("Română", "ro")
        settings_form.addRow(tr("Language:"), self._quarter_field(self.language_combo))

        settings_group.setLayout(settings_form)
        layout.addWidget(settings_group)

        # Buttons row
        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(10)

        # Edit button - visible when not editing
        self.edit_button = QPushButton(tr("Edit"))
        self.edit_button.setStyleSheet(self.theme.button("success"))
        self.edit_button.setMinimumHeight(40)
        self.edit_button.setMaximumWidth(200)
        self.edit_button.clicked.connect(self.start_editing)
        buttons_layout.addWidget(self.edit_button)

        # Save button - visible when editing
        self.save_button = QPushButton(tr("Save"))
        self.save_button.setStyleSheet(self.theme.button("success"))
        self.save_button.setMinimumHeight(40)
        self.save_button.setMaximumWidth(200)
        self.save_button.clicked.connect(self.save_settings)
        buttons_layout.addWidget(self.save_button)

        # Cancel button - visible when editing
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.setStyleSheet(self.theme.button("cancel"))
        self.cancel_button.setMinimumHeight(40)
        self.cancel_button.setMaximumWidth(200)
        self.cancel_button.clicked.connect(self.cancel_editing)
        buttons_layout.addWidget(self.cancel_button)

        buttons_layout.addStretch()
        layout.addLayout(buttons_layout)

        # Database Backup Section
        backup_group = QGroupBox(tr("Database Backup"))
        backup_group.setStyleSheet(self.theme.groupbox())
        backup_layout = QVBoxLayout()
        backup_layout.setSpacing(15)

        backup_info = QLabel(tr("Create a backup of your database to protect your data."))
        backup_info.setStyleSheet(self.theme.info_label())
        backup_info.setWordWrap(True)
        backup_layout.addWidget(backup_info)

        backup_button_layout = QHBoxLayout()
        backup_btn = QPushButton(tr("💾 Create Backup Now"))
        backup_btn.setStyleSheet(self.theme.button("primary"))
        backup_btn.setMinimumHeight(40)
        backup_btn.setMaximumWidth(250)
        backup_btn.clicked.connect(self.create_manual_backup)
        backup_button_layout.addWidget(backup_btn)
        backup_button_layout.addStretch()

        backup_layout.addLayout(backup_button_layout)
        backup_group.setLayout(backup_layout)
        layout.addWidget(backup_group)

        # Updates section -----------------------------------------------
        updates_group = QGroupBox(tr("Updates"))
        updates_group.setStyleSheet(self.theme.groupbox())
        updates_layout = QVBoxLayout()
        updates_layout.setSpacing(15)

        self.current_version_label = QLabel(
            tr("Current version: {version}").format(version=__version__)
        )
        self.current_version_label.setStyleSheet(self.theme.info_label())
        updates_layout.addWidget(self.current_version_label)

        self.update_status_label = QLabel(tr("Click the button to check for updates."))
        self.update_status_label.setStyleSheet(self.theme.info_label())
        self.update_status_label.setWordWrap(True)
        updates_layout.addWidget(self.update_status_label)

        check_layout = QHBoxLayout()
        self.check_update_button = QPushButton(tr("🔄 Check for Updates"))
        self.check_update_button.setStyleSheet(self.theme.button("primary"))
        self.check_update_button.setMinimumHeight(40)
        self.check_update_button.setMaximumWidth(250)
        self.check_update_button.clicked.connect(self.on_check_update_clicked)
        check_layout.addWidget(self.check_update_button)

        self.install_zip_button = QPushButton(tr("📦 Install Update from ZIP..."))
        self.install_zip_button.setStyleSheet(self.theme.button("gray"))
        self.install_zip_button.setMinimumHeight(40)
        self.install_zip_button.setMaximumWidth(280)
        self.install_zip_button.setToolTip(
            tr("Choose an update ZIP you downloaded yourself from the Neloaica releases page.")
        )
        self.install_zip_button.clicked.connect(self.on_install_from_zip_clicked)
        check_layout.addWidget(self.install_zip_button)
        check_layout.addStretch()
        updates_layout.addLayout(check_layout)

        updates_group.setLayout(updates_layout)
        layout.addWidget(updates_group)

        layout.addStretch()

    def _quarter_field(self, widget):
        """Register a settings field to stay a quarter of the group, at a shared height."""
        widget.setMinimumHeight(40)
        widget.setMaximumWidth(self._QUARTER_FALLBACK_WIDTH)
        self._quarter_widgets.append(widget)
        return widget

    _QUARTER_FALLBACK_WIDTH = 250

    def _apply_quarter_width(self):
        width = max(160, self._settings_group.width() // 4)
        for widget in self._quarter_widgets:
            widget.setMaximumWidth(width)

    def eventFilter(self, watched, event):  # noqa: N802 (Qt naming)
        # React to the group's own resize: the page resizes before its layout has
        # given the group its new width, so the page's resizeEvent would be one step behind.
        if watched is self._settings_group and event.type() == QEvent.Type.Resize:
            self._apply_quarter_width()
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        """Reload settings when the page is shown."""
        super().showEvent(event)
        self.load_settings()
        self.set_editing(False)

    def set_editing(self, editing: bool):
        """Toggle between editing and read-only mode."""
        self.tva_input.setReadOnly(not editing)
        self.receipt_number_input.setReadOnly(not editing)
        # Keep the combo enabled (a disabled one renders grey) but ignore input when not editing.
        self.language_combo.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, not editing
        )
        self.language_combo.setFocusPolicy(
            Qt.FocusPolicy.StrongFocus if editing else Qt.FocusPolicy.NoFocus
        )

        # White fields while editing, grey (same shade for all three) when read-only.
        if editing:
            self.tva_input.setStyleSheet(self.theme.line_edit())
            self.receipt_number_input.setStyleSheet(self.theme.line_edit())
            self.language_combo.setStyleSheet(self.theme.combobox())
        else:
            self.tva_input.setStyleSheet(self.theme.line_edit_readonly())
            self.receipt_number_input.setStyleSheet(self.theme.line_edit_readonly())
            self.language_combo.setStyleSheet(
                self.theme.combobox()
                + "QComboBox { background-color: #e0e0e0; color: #7f8c8d; }"
                + "QComboBox:focus { border-color: #bdc3c7; }"
            )

        # Show/hide buttons
        self.edit_button.setVisible(not editing)
        self.save_button.setVisible(editing)
        self.cancel_button.setVisible(editing)

    def start_editing(self):
        """Enter editing mode."""
        self.set_editing(True)
        self.tva_input.setFocus()

    def cancel_editing(self):
        """Cancel editing and restore values from database."""
        self.load_settings()
        self.set_editing(False)

    def on_tva_text_changed(self, text):
        """Validate TVA input to only allow decimal numbers."""
        if self._tva_updating:
            return
        self._tva_updating = True

        cursor_pos = self.tva_input.cursorPosition()

        # Allow only digits and one decimal point
        parts = text.split(".")
        integer_part = parts[0]
        decimal_part = parts[1] if len(parts) > 1 else None

        # Keep only digits
        digits = "".join(c for c in integer_part if c.isdigit())

        formatted = digits

        if decimal_part is not None:
            dec_digits = "".join(c for c in decimal_part if c.isdigit())[:2]
            formatted = formatted + "." + dec_digits

        self.tva_input.setText(formatted)
        self.tva_input.setCursorPosition(min(cursor_pos, len(formatted)))

        self._tva_updating = False

    def on_receipt_number_text_changed(self, text):
        """Validate receipt number input to only allow positive integers."""
        if self._receipt_number_updating:
            return
        self._receipt_number_updating = True

        cursor_pos = self.receipt_number_input.cursorPosition()

        # Keep only digits
        digits = "".join(c for c in text if c.isdigit())

        # Remove leading zeros (but keep at least "0" if that's all there is)
        if len(digits) > 1:
            digits = digits.lstrip("0") or "0"

        self.receipt_number_input.setText(digits)
        self.receipt_number_input.setCursorPosition(min(cursor_pos, len(digits)))

        self._receipt_number_updating = False

    def load_settings(self):
        """Load settings from database."""
        tva = get_tva()
        self._tva_updating = True
        if tva == int(tva):
            self.tva_input.setText(str(int(tva)))
        else:
            self.tva_input.setText(f"{tva:.2f}")
        self._tva_updating = False

        receipt_number = get_receipt_number()
        self._receipt_number_updating = True
        self.receipt_number_input.setText(str(receipt_number))
        self._receipt_number_updating = False

        language = get_language()
        language_index = self.language_combo.findData(language)
        self.language_combo.setCurrentIndex(language_index if language_index >= 0 else 0)

    def save_settings(self):
        """Save settings to database."""
        # Validate TVA
        tva_text = self.tva_input.text().strip()
        try:
            tva_value = float(tva_text) if tva_text else 0.0
        except ValueError:
            tva_value = 0.0

        if tva_value < 0 or tva_value > 100:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(tr("Validation Error"))
            msg.setText(tr("TVA must be between 0 and 100."))
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            localize_message_box(msg)
            msg.setStyleSheet(self.theme.message_box_confirm())
            msg.exec()
            return

        # Validate Receipt Number
        receipt_text = self.receipt_number_input.text().strip()
        try:
            receipt_value = int(receipt_text) if receipt_text else 1
        except ValueError:
            receipt_value = 1

        if receipt_value < 1:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(tr("Validation Error"))
            msg.setText(tr("Receipt number must be at least 1."))
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            localize_message_box(msg)
            msg.setStyleSheet(self.theme.message_box_confirm())
            msg.exec()
            return

        update_tva(tva_value)
        update_receipt_number(receipt_value)
        language = self.language_combo.currentData()
        update_language(language)
        self.set_editing(False)

        if language != current_language():
            saved_text = tr(
                "Settings have been saved. Restart the application to use the new language."
            )
        else:
            saved_text = tr("Settings have been saved successfully!")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle(tr("Settings Saved"))
        msg.setText(saved_text)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        localize_message_box(msg)
        msg.setStyleSheet(self.theme.message_box_confirm())
        msg.exec()

    def create_manual_backup(self):
        """Create a manual database backup."""
        backup_path, success = create_backup("manual")

        if success:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle(tr("Backup Created"))
            msg.setText(
                tr("Database backup created successfully!\n\nLocation:\n{path}").format(
                    path=backup_path
                )
            )
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            localize_message_box(msg)
            msg.setStyleSheet(self.theme.message_box_confirm())
            msg.exec()
        else:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(tr("Backup Failed"))
            msg.setText(tr("Failed to create database backup. Please try again."))
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            localize_message_box(msg)
            msg.setStyleSheet(self.theme.message_box_confirm())
            msg.exec()

    # ------------------------------------------------------------------
    # Auto-update flow
    # ------------------------------------------------------------------

    def set_update_orchestrator_factory(self, factory):
        """Inject a custom factory (used by tests).

        ``factory`` must be a no-arg callable returning a configured
        :class:`UpdateOrchestrator`.
        """
        self._orchestrator_factory = factory

    def on_check_update_clicked(self):
        """Handler for the "Check for Updates" button."""
        if self._check_worker is not None and self._check_worker.isRunning():
            return
        self.check_update_button.setEnabled(False)
        self.update_status_label.setText(tr("Checking for updates..."))

        try:
            orchestrator = self._orchestrator_factory()
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Failed to build update orchestrator")
            self._show_update_error(
                tr("Could not start the update check: {error}").format(error=exc)
            )
            self.check_update_button.setEnabled(True)
            return

        self._orchestrator = orchestrator
        # NOTE: deliberately no ``parent=self`` here. ``QThread`` and
        # ``QObject`` parent ownership combined can crash on tear-down
        # if the parent is destroyed while ``run()`` is still active.
        # We instead hold a strong reference on ``self`` so the
        # worker is alive as long as the page is, and we explicitly
        # ``wait()`` for it in ``_cleanup_check_worker`` /
        # ``closeEvent``.
        self._check_worker = UpdateCheckWorker(orchestrator)
        self._check_worker.finished_ok.connect(self._on_check_finished)
        self._check_worker.failed.connect(self._on_check_failed)
        self._check_worker.finished.connect(self._cleanup_check_worker)
        self._check_worker.start()

    def _cleanup_check_worker(self):
        """Slot for ``QThread.finished``.

        We do NOT call ``deleteLater`` here — the worker is parented
        to the page so Qt cleans it up when the page itself is
        destroyed. Calling ``deleteLater`` from the worker's own
        ``finished`` signal can race with pending queued signals
        (``finished_ok``/``failed``) and crash under pytest-qt.
        """
        worker = self._check_worker
        if worker is None:
            return
        worker.wait(2000)
        self._check_worker = None

    def closeEvent(self, event):  # noqa: N802 (Qt naming)
        """Block until any background worker finishes before tear-down.

        Without this Qt can destroy ``self`` while a ``QThread`` is
        still inside ``run()`` and the interpreter crashes with an
        access violation under pytest-qt.
        """
        worker = self._check_worker
        if worker is not None and worker.isRunning():
            worker.wait(2000)
        super().closeEvent(event)

    def _on_check_finished(self, info):
        """Slot for ``UpdateCheckWorker.finished_ok``."""
        self.check_update_button.setEnabled(True)
        if info is None:
            self.update_status_label.setText(
                tr("You are on the latest version ({version}).").format(version=__version__)
            )
            return

        self.update_status_label.setText(
            tr("Version {version} is available (current: {current}).").format(
                version=info.version, current=__version__
            )
        )
        self._prompt_to_download(info)

    def _on_check_failed(self, message: str):
        """Slot for ``UpdateCheckWorker.failed``."""
        self.check_update_button.setEnabled(True)
        self.update_status_label.setText(tr("Update check failed. See details in the dialog."))
        self._show_update_error(
            tr(
                "Could not check for updates:\n\n{message}\n\n"
                "Check your internet connection and try again."
            ).format(message=message)
        )

    def _prompt_to_download(self, info: UpdateInfo):
        """Ask the user whether to download the new version."""
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle(tr("Update Available"))
        text = tr(
            "Version {version} is available.\nCurrent version: {current}.\n\n"
            "Download and install it now? The app will restart at the end."
        ).format(version=info.version, current=__version__)
        if info.mandatory:
            text = tr("[Mandatory update]") + "\n\n" + text
        msg.setText(text)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg)
        msg.setDefaultButton(QMessageBox.StandardButton.Yes)
        msg.setStyleSheet(self.theme.message_box_confirm())
        if msg.exec() != QMessageBox.StandardButton.Yes:
            self.update_status_label.setText(
                tr("Version {version} is available but was not downloaded.").format(
                    version=info.version
                )
            )
            return

        self._start_download(info)

    def _start_download(self, info: UpdateInfo):
        """Open the progress dialog and run the download."""
        dialog = UpdateProgressDialog(self._orchestrator, info, parent=self)
        dialog.start()
        result = dialog.exec()

        if result != QDialog.DialogCode.Accepted:
            error = dialog.error_message
            if error and dialog.certificate_error is True and self._start_browser_download(info):
                return
            if error:
                self.update_status_label.setText(tr("Download failed."))
                self._show_update_error(
                    tr("Update download failed:\n\n{error}").format(error=error)
                )
            else:
                self.update_status_label.setText(tr("Download was cancelled."))
            return

        download = dialog.download_result
        if download is None:  # pragma: no cover - defensive
            self.update_status_label.setText(tr("Download finished without a result."))
            return

        self._prompt_to_apply(download)

    def _start_browser_download(self, info: UpdateInfo) -> bool:
        url = QUrl(info.download_url)
        directory = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        if (
            not directory
            or not info.sha256
            or not re.fullmatch(r"[a-fA-F0-9]{64}", info.sha256)
            or not url.isValid()
            or url.scheme() != "https"
            or not url.host()
            or not url.fileName().lower().endswith(".zip")
            or not QDesktopServices.openUrl(url)
        ):
            return False

        self.update_status_label.setText(tr("Downloading the update in your browser..."))
        dialog = UpdateProgressDialog(
            self._orchestrator, info, parent=self, browser_directory=Path(directory)
        )
        dialog.start()
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.download_result is not None:
            self._apply_download(dialog.download_result)
        elif dialog.error_message:
            self.update_status_label.setText(tr("Download failed."))
            self._show_update_error(
                tr("Update download failed:\n\n{error}").format(error=dialog.error_message)
                + "\n\n"
                + tr(
                    "You can also download the ZIP yourself and install it with "
                    '"Install Update from ZIP...".'
                )
            )
        else:
            self.update_status_label.setText(tr("Download was cancelled."))
        return True

    # ------------------------------------------------------------------
    # Manual install: the user downloaded the update ZIP themselves
    # ------------------------------------------------------------------

    def on_install_from_zip_clicked(self):
        """Let the user pick a downloaded update ZIP and install it."""
        start_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        filename, _ = QFileDialog.getOpenFileName(
            self, tr("Choose the update ZIP"), start_dir or "", tr("Update archive (*.zip)")
        )
        if filename:
            self.install_update_from_archive(Path(filename))

    def install_update_from_archive(self, path: Path):
        """Validate, stage and (after confirmation) install a hand-downloaded update ZIP."""
        path = Path(path)
        try:
            orchestrator = self._ensure_orchestrator()
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Failed to build update orchestrator")
            self._show_update_error(
                tr("Could not start the update check: {error}").format(error=exc)
            )
            return

        try:
            archive = inspect_manual_archive(path, orchestrator.current_version)
        except ManualArchiveError as exc:
            self.update_status_label.setText(tr("The update file was not accepted."))
            self._show_update_error(self._manual_archive_message(exc, path))
            return

        expected_sha256 = self._published_sha256(orchestrator, archive.version)
        info = UpdateInfo(
            version=archive.version,
            channel=UpdateChannel.STABLE,
            download_url=archive.path.resolve().as_uri(),
            sha256=expected_sha256,
        )
        dialog = UpdateProgressDialog(orchestrator, info, parent=self, local_archive=archive.path)
        dialog.start()
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.download_result is None:
            if dialog.error_message:
                self.update_status_label.setText(tr("The update file could not be prepared."))
                self._show_update_error(
                    tr("The update file could not be prepared:\n\n{error}").format(
                        error=dialog.error_message
                    )
                )
            else:
                self.update_status_label.setText(tr("Installation was cancelled."))
            return

        self._prompt_to_install_manual(dialog.download_result, verified=expected_sha256 is not None)

    def _ensure_orchestrator(self):
        if self._orchestrator is None:
            self._orchestrator = self._orchestrator_factory()
        return self._orchestrator

    @staticmethod
    def _published_sha256(orchestrator, version):
        """The manifest hash for ``version`` if a check already fetched it, else ``None``."""
        info = getattr(orchestrator, "last_info", None)
        if info is not None and info.sha256 and info.version == version:
            return info.sha256
        return None

    @staticmethod
    def _manual_archive_message(error: ManualArchiveError, path: Path) -> str:
        reason = error.reason
        if reason == "missing":
            return tr("The file does not exist:\n{path}").format(path=path)
        if reason == "no_version":
            return tr(
                'The version could not be read from the file name "{name}".\n\n'
                "Keep the original name from the releases page, "
                "for example Neloaica-v1.2.3-windows.zip."
            ).format(name=path.name)
        if reason == "not_newer":
            return tr(
                "This file is not newer than the installed version ({version}).\n\n"
                "Choose a more recent update."
            ).format(version=__version__)
        if reason == "not_zip":
            return tr('"{name}" is not a valid ZIP archive.').format(name=path.name)
        if reason == "unsafe_contents":
            return tr(
                '"{name}" is password protected or contains files outside the install '
                "folder, so it was not accepted."
            ).format(name=path.name)
        if reason == "no_executable":
            return tr(
                '"{name}" does not look like a Neloaica release '
                "(Neloaica.exe is missing, or the folders are not laid out as expected)."
            ).format(name=path.name)
        return str(error)

    def _prompt_to_install_manual(self, download, verified: bool):
        """Final confirmation before the app closes and the update is installed."""
        text = tr("Install version {version} from\n{filename}\n\nSHA-256: {sha256}\n\n").format(
            version=download.info.version,
            filename=download.path.name,
            sha256=download.sha256,
        )
        if verified:
            text += tr("The file matches the published release.")
        else:
            text += tr(
                "Its authenticity could not be checked against the published release. "
                "Continue only if you downloaded it yourself from the official "
                "Neloaica releases page."
            )
        text += "\n\n" + tr(
            "The app needs to close to install it. "
            "It will restart automatically at the end. Continue?"
        )

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question if verified else QMessageBox.Icon.Warning)
        msg.setWindowTitle(tr("Install Update?"))
        msg.setText(text)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg)
        # An unverified file defaults to "No" so Enter cannot install it by accident.
        msg.setDefaultButton(
            QMessageBox.StandardButton.Yes if verified else QMessageBox.StandardButton.No
        )
        msg.setStyleSheet(self.theme.message_box_confirm())
        if msg.exec() != QMessageBox.StandardButton.Yes:
            self.update_status_label.setText(
                tr("Update {version} is staged at {path}. Click again to install it.").format(
                    version=download.info.version, path=download.path
                )
            )
            return

        self._apply_download(download)

    def _prompt_to_apply(self, download):
        """Ask the user whether to apply the freshly downloaded update."""
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle(tr("Install Update?"))
        msg.setText(
            tr(
                "Version {version} has been downloaded.\n\n"
                "The app needs to close to install it. "
                "It will restart automatically at the end. Continue?"
            ).format(version=download.info.version)
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        localize_message_box(msg)
        msg.setDefaultButton(QMessageBox.StandardButton.Yes)
        msg.setStyleSheet(self.theme.message_box_confirm())
        if msg.exec() != QMessageBox.StandardButton.Yes:
            self.update_status_label.setText(
                tr("Update {version} is staged at {path}. Click again to install it.").format(
                    version=download.info.version, path=download.path
                )
            )
            return

        self._apply_download(download)

    def _apply_download(self, download):
        try:
            self._orchestrator.apply(download)
        except UpdateApplyError as exc:
            logger.warning("Apply failed: %s", exc)
            self.update_status_label.setText(tr("Install failed."))
            self._show_update_error(tr("Update install failed:\n\n{error}").format(error=exc))
            return

        # The helper script is now waiting for THIS process to die so
        # it can swap directories. Closing the Qt event loop is the
        # cleanest way to do that.
        self.update_status_label.setText(tr("Closing the application to finalise the install..."))
        QApplication.instance().quit()

    def _show_update_error(self, message: str):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle(tr("Updates"))
        msg.setText(message)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        localize_message_box(msg)
        msg.setStyleSheet(self.theme.message_box_confirm())
        msg.exec()


def _default_orchestrator_factory() -> UpdateOrchestrator:
    """Build an :class:`UpdateOrchestrator` for the running app.

    Kept at module level so :class:`SettingsPage.set_update_orchestrator_factory`
    can swap in a test stub without subclassing.
    """
    return UpdateOrchestrator(Version.coerce(__version__))
