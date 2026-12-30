"""Qt-side glue for the auto-updater.

This module is the thin layer that bridges the Qt event loop with the
GUI-agnostic :mod:`src.services.updater` package. It lives under
``src/widgets/`` precisely so the ``src/services/updater/`` subtree
stays Qt-free (and therefore trivially importable from CLI scripts /
unit tests that do not pull in PySide6).

What it exposes:

* :class:`UpdateCheckWorker` - runs ``orchestrator.check()`` on a
  background ``QThread`` and emits ``finished_ok(info_or_none)`` /
  ``failed(message)`` when done.
* :class:`UpdateDownloadWorker` - runs ``orchestrator.download(info)``
  on a background thread, forwards every progress callback as a
  ``progress(bytes_done, total_or_minus_one)`` signal (Qt's signal
  marshalling cannot carry ``None``, so the total is emitted as -1
  when the server omits ``Content-Length``).
* :class:`UpdateProgressDialog` - a small ``QDialog`` with a
  determinate progress bar, status label and Cancel button. Used
  from :class:`SettingsPage` but reusable from any other place that
  wants to surface a download.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QProgressBar,
    QVBoxLayout,
)

from src.i18n import tr
from src.services.updater import (
    DownloadResult,
    UpdateCheckError,
    UpdateDownloadError,
    UpdateError,
    UpdateInfo,
    UpdateOrchestrator,
)
from src.services.updater.download import UpdateCertificateError
from src.styles.theme_manager import ThemeManager

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------


class UpdateCheckWorker(QThread):
    """Run ``orchestrator.check()`` off the GUI thread.

    Emits exactly one of :attr:`finished_ok` or :attr:`failed`. Both
    signals are connected with ``Qt.QueuedConnection`` by default so
    receivers run on the GUI thread regardless of which thread the
    worker is destroyed from.
    """

    #: Emitted on success. Argument is the :class:`UpdateInfo` for an
    #: available update, or ``None`` when the current version is the
    #: latest one.
    finished_ok = Signal(object)

    #: Emitted on failure. Argument is a human-readable error message
    #: ready to be shown in a dialog box.
    failed = Signal(str)

    def __init__(self, orchestrator: UpdateOrchestrator, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._orchestrator = orchestrator

    def run(self) -> None:
        try:
            info = self._orchestrator.check()
        except UpdateCheckError as exc:
            logger.warning("Update check failed: %s", exc)
            self.failed.emit(str(exc))
        except UpdateError as exc:
            logger.warning("Update check error: %s", exc)
            self.failed.emit(str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Unexpected error during update check")
            self.failed.emit(tr("Unexpected error: {error}").format(error=exc))
        else:
            self.finished_ok.emit(info)


class UpdateDownloadWorker(QThread):
    """Run ``orchestrator.download(info)`` off the GUI thread.

    Progress is reported through :attr:`progress`. Because Qt signal
    marshalling cannot carry ``None`` natively across threads, the
    "total bytes" field is emitted as ``-1`` when the server does not
    advertise ``Content-Length``.

    Cancellation is cooperative: call :meth:`request_cancel` and the
    next chunk reported by the downloader aborts the run, emitting
    :attr:`failed` with a "cancelled" message.
    """

    progress = Signal(int, int)  # bytes_done, total_or_minus_one
    finished_ok = Signal(object)  # DownloadResult
    certificate_failed = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        orchestrator: UpdateOrchestrator,
        info: UpdateInfo,
        parent: Optional[QObject] = None,
        *,
        browser_directory: Optional[Path] = None,
        local_archive: Optional[Path] = None,
    ) -> None:
        super().__init__(parent)
        self._orchestrator = orchestrator
        self._info = info
        self._cancel_requested = False
        self._browser_directory = browser_directory
        self._local_archive = local_archive

    def request_cancel(self) -> None:
        """Schedule cancellation; takes effect at the next chunk."""
        self._cancel_requested = True

    def _on_progress(self, done: int, total: Optional[int]) -> None:
        # Qt cannot serialise ``None`` over a signal of (int, int).
        self.progress.emit(done, total if total is not None else -1)

    def _is_cancelled(self) -> bool:
        return self._cancel_requested

    def run(self) -> None:
        try:
            if self._local_archive is not None:
                result = self._orchestrator.stage_local_archive(
                    self._info,
                    self._local_archive,
                    on_progress=self._on_progress,
                    cancel=self._is_cancelled,
                )
            elif self._browser_directory is None:
                result = self._orchestrator.download(
                    self._info,
                    on_progress=self._on_progress,
                    cancel=self._is_cancelled,
                )
            else:
                result = self._orchestrator.downloader.wait_for_browser_download(
                    self._info, self._browser_directory, cancel=self._is_cancelled
                )
        except UpdateCertificateError as exc:
            logger.warning("Update certificate verification failed: %s", exc)
            self.certificate_failed.emit(str(exc))
        except UpdateDownloadError as exc:
            logger.warning("Update download failed: %s", exc)
            self.failed.emit(str(exc))
        except UpdateError as exc:
            logger.warning("Update download error: %s", exc)
            self.failed.emit(str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Unexpected error during update download")
            self.failed.emit(tr("Unexpected error: {error}").format(error=exc))
        else:
            self.finished_ok.emit(result)


# ---------------------------------------------------------------------------
# Progress dialog
# ---------------------------------------------------------------------------


class UpdateProgressDialog(QDialog):
    """Modal dialog with a determinate progress bar.

    Wraps :class:`UpdateDownloadWorker` for convenience. The caller
    constructs the dialog with an orchestrator + ``UpdateInfo`` and
    calls :meth:`start`. ``exec()`` returns ``QDialog.Accepted`` on a
    successful download (``result()`` exposed via
    :attr:`download_result`), ``Rejected`` on cancel or error.
    """

    def __init__(
        self,
        orchestrator: UpdateOrchestrator,
        info: UpdateInfo,
        parent: Optional[QObject] = None,
        *,
        browser_directory: Optional[Path] = None,
        local_archive: Optional[Path] = None,
    ) -> None:
        super().__init__(parent)
        self._local = local_archive is not None
        title = (
            tr("Preparing Neloaica v{version}")
            if self._local
            else tr("Downloading Neloaica v{version}")
        )
        self.setWindowTitle(title.format(version=info.version))
        self.setModal(True)
        self.setMinimumWidth(460)
        # Match the rest of the app (white background, dark text,
        # styled progress bar + Cancel button) so the dialog stays
        # readable instead of falling back to the Qt platform default
        # which renders white text on white background here.
        self.setStyleSheet(ThemeManager().progress_dialog())

        self._info = info
        self._download_result: Optional[DownloadResult] = None
        self._error: Optional[str] = None
        self.certificate_error = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self._status = QLabel(tr("Downloading version {version}...").format(version=info.version))
        if browser_directory is not None:
            self._status.setText(
                tr("Waiting for the verified ZIP in {folder}.").format(folder=browser_directory)
            )
        elif local_archive is not None:
            self._status.setText(
                tr("Copying and verifying {file}...").format(file=Path(local_archive).name)
            )
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # indeterminate until first progress event
        self._bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._bar)

        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        cancel_button = self._buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_button is not None:
            cancel_button.setText(tr("Cancel"))
        self._buttons.rejected.connect(self._on_cancel_clicked)
        layout.addWidget(self._buttons)

        self._worker = UpdateDownloadWorker(
            orchestrator,
            info,
            parent=self,
            browser_directory=browser_directory,
            local_archive=local_archive,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_finished_ok)
        self._worker.failed.connect(self._on_failed)
        self._worker.certificate_failed.connect(self._on_certificate_failed)

    # ---------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------

    @property
    def download_result(self) -> Optional[DownloadResult]:
        return self._download_result

    @property
    def error_message(self) -> Optional[str]:
        return self._error

    def start(self) -> None:
        """Kick off the background download. Safe to call before exec()."""
        self._worker.start()

    # ---------------------------------------------------------------
    # Slots
    # ---------------------------------------------------------------

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            if self._bar.maximum() != total:
                self._bar.setRange(0, total)
            self._bar.setValue(done)
            percent = int(done * 100 / total)
            template = (
                tr("Preparing version {version}... {percent}% ({done} / {total})")
                if self._local
                else tr("Downloading version {version}... {percent}% ({done} / {total})")
            )
            self._status.setText(
                template.format(
                    version=self._info.version,
                    percent=percent,
                    done=_format_bytes(done),
                    total=_format_bytes(total),
                )
            )
        else:
            # Unknown total — keep the bar marquee-style but still
            # display the number of bytes received.
            self._status.setText(
                tr("Downloading version {version}... {done}").format(
                    version=self._info.version, done=_format_bytes(done)
                )
            )

    def _on_finished_ok(self, result: DownloadResult) -> None:
        self._download_result = result
        self.accept()

    def _on_certificate_failed(self, message: str) -> None:
        self.certificate_error = True
        self._on_failed(message)

    def _on_failed(self, message: str) -> None:
        if self._buttons.button(QDialogButtonBox.StandardButton.Cancel).isEnabled():
            self._error = message
        super().reject()

    def _on_cancel_clicked(self) -> None:
        self._status.setText(tr("Cancelling download..."))
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setEnabled(False)
        self._worker.request_cancel()

    def reject(self) -> None:
        if self._worker.isRunning():
            self._on_cancel_clicked()
        else:
            super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        # If the user closes the window directly, behave like Cancel
        # and make sure the worker has a chance to clean up its
        # partial files before we tear it down.
        if self._worker.isRunning():
            self._worker.request_cancel()
            self._worker.wait(2000)
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _format_bytes(value: int) -> str:
    """Pretty-print a byte count for the status line."""
    if value < 1024:
        return f"{value} B"
    if value < 1024 * 1024:
        return f"{value / 1024:.1f} KB"
    if value < 1024 * 1024 * 1024:
        return f"{value / (1024 * 1024):.1f} MB"
    return f"{value / (1024 * 1024 * 1024):.2f} GB"


__all__ = [
    "UpdateCheckWorker",
    "UpdateDownloadWorker",
    "UpdateProgressDialog",
]
