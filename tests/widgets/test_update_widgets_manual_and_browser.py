"""Tests for the browser-fallback and manual-ZIP modes of the update widgets.

Like ``test_update_widgets.py`` these tests drive the worker's ``run()``
synchronously instead of starting a real ``QThread``.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtWidgets import QDialog, QDialogButtonBox

from src.services.updater import (
    DownloadResult,
    UpdateCertificateError,
    UpdateChannel,
    UpdateDownloadError,
    UpdateInfo,
)
from src.widgets.update_widgets import UpdateDownloadWorker, UpdateProgressDialog


def _info(version="1.2.3"):
    return UpdateInfo.from_manifest_entry(
        UpdateChannel.STABLE,
        {
            "version": version,
            "download_url": f"https://example.com/Neloaica-v{version}-windows.zip",
        },
    )


def _result(info, path=Path("/tmp/x.zip")):
    return DownloadResult(path=path, bytes_downloaded=1, sha256="a" * 64, info=info)


# ---------------------------------------------------------------------------
# Worker routing
# ---------------------------------------------------------------------------


class TestWorkerModes:
    def test_default_mode_downloads_over_http(self, qapp):
        info = _info()
        orch = MagicMock()
        orch.download.return_value = _result(info)
        worker = UpdateDownloadWorker(orch, info)
        worker.run()
        orch.download.assert_called_once()
        orch.stage_local_archive.assert_not_called()
        orch.downloader.wait_for_browser_download.assert_not_called()

    def test_local_archive_mode_stages_the_file(self, qapp, tmp_path):
        info = _info()
        source = tmp_path / "Neloaica-v1.2.3.zip"
        orch = MagicMock()
        orch.stage_local_archive.return_value = _result(info)
        worker = UpdateDownloadWorker(orch, info, local_archive=source)
        emitted = []
        worker.finished_ok.connect(emitted.append)
        worker.run()

        orch.stage_local_archive.assert_called_once()
        args, kwargs = orch.stage_local_archive.call_args
        assert args == (info, source)
        assert callable(kwargs["on_progress"])
        assert callable(kwargs["cancel"])
        orch.download.assert_not_called()
        assert len(emitted) == 1

    def test_local_archive_mode_forwards_cancel_flag(self, qapp, tmp_path):
        info = _info()
        orch = MagicMock()
        captured = {}

        def _stage(info_, source, *, on_progress=None, cancel=None):
            captured["cancel"] = cancel
            return _result(info_)

        orch.stage_local_archive.side_effect = _stage
        worker = UpdateDownloadWorker(orch, info, local_archive=tmp_path / "a.zip")
        worker.run()
        assert captured["cancel"]() is False
        worker.request_cancel()
        assert captured["cancel"]() is True

    def test_browser_mode_waits_in_the_given_folder(self, qapp, tmp_path):
        info = _info()
        orch = MagicMock()
        orch.downloader.wait_for_browser_download.return_value = _result(info)
        worker = UpdateDownloadWorker(orch, info, browser_directory=tmp_path)
        worker.run()
        args, kwargs = orch.downloader.wait_for_browser_download.call_args
        assert args == (info, tmp_path)
        assert callable(kwargs["cancel"])
        orch.download.assert_not_called()
        orch.stage_local_archive.assert_not_called()

    def test_local_archive_wins_over_browser_directory(self, qapp, tmp_path):
        info = _info()
        orch = MagicMock()
        orch.stage_local_archive.return_value = _result(info)
        worker = UpdateDownloadWorker(
            orch, info, browser_directory=tmp_path, local_archive=tmp_path / "a.zip"
        )
        worker.run()
        orch.stage_local_archive.assert_called_once()
        orch.downloader.wait_for_browser_download.assert_not_called()


class TestWorkerErrors:
    def test_certificate_error_uses_dedicated_signal(self, qapp):
        info = _info()
        orch = MagicMock()
        orch.download.side_effect = UpdateCertificateError("tls broke")
        worker = UpdateDownloadWorker(orch, info)
        cert, failed = [], []
        worker.certificate_failed.connect(cert.append)
        worker.failed.connect(failed.append)
        worker.run()
        assert cert == ["tls broke"]
        assert failed == []

    def test_plain_download_error_uses_failed_signal(self, qapp):
        info = _info()
        orch = MagicMock()
        orch.download.side_effect = UpdateDownloadError("network")
        worker = UpdateDownloadWorker(orch, info)
        cert, failed = [], []
        worker.certificate_failed.connect(cert.append)
        worker.failed.connect(failed.append)
        worker.run()
        assert failed == ["network"]
        assert cert == []

    def test_local_archive_error_is_reported(self, qapp, tmp_path):
        info = _info()
        orch = MagicMock()
        orch.stage_local_archive.side_effect = UpdateDownloadError("hash mismatch")
        worker = UpdateDownloadWorker(orch, info, local_archive=tmp_path / "a.zip")
        failed = []
        worker.failed.connect(failed.append)
        worker.run()
        assert failed == ["hash mismatch"]


# ---------------------------------------------------------------------------
# Dialog
# ---------------------------------------------------------------------------


class TestDialogManualMode:
    def test_title_and_status_mention_preparing(self, qtbot, tmp_path):
        info = _info("2.0.0")
        dialog = UpdateProgressDialog(MagicMock(), info, local_archive=tmp_path / "pkg.zip")
        qtbot.addWidget(dialog)
        assert "2.0.0" in dialog.windowTitle()
        assert "Downloading" not in dialog.windowTitle()
        assert "pkg.zip" in dialog._status.text()

    def test_progress_text_uses_preparing_wording(self, qtbot, tmp_path):
        info = _info("2.0.0")
        dialog = UpdateProgressDialog(MagicMock(), info, local_archive=tmp_path / "pkg.zip")
        qtbot.addWidget(dialog)
        dialog._on_progress(50, 100)
        assert "50%" in dialog._status.text()
        assert "Downloading" not in dialog._status.text()

    def test_normal_mode_keeps_downloading_wording(self, qtbot):
        info = _info("2.0.0")
        dialog = UpdateProgressDialog(MagicMock(), info)
        qtbot.addWidget(dialog)
        assert "Downloading" in dialog.windowTitle()
        dialog._on_progress(50, 100)
        assert "Downloading" in dialog._status.text()

    def test_success_accepts_and_exposes_result(self, qtbot, tmp_path):
        info = _info()
        orch = MagicMock()
        result = _result(info, tmp_path / "x.zip")
        orch.stage_local_archive.return_value = result
        dialog = UpdateProgressDialog(orch, info, local_archive=tmp_path / "pkg.zip")
        qtbot.addWidget(dialog)
        dialog._worker.run()
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert dialog.download_result is result

    def test_failure_rejects_with_message(self, qtbot, tmp_path):
        info = _info()
        orch = MagicMock()
        orch.stage_local_archive.side_effect = UpdateDownloadError("bad hash")
        dialog = UpdateProgressDialog(orch, info, local_archive=tmp_path / "pkg.zip")
        qtbot.addWidget(dialog)
        dialog._worker.run()
        assert dialog.result() == QDialog.DialogCode.Rejected
        assert "bad hash" in (dialog.error_message or "")
        assert dialog.certificate_error is False


class TestDialogCertificateAndCancel:
    def test_certificate_error_sets_flag_and_message(self, qtbot):
        info = _info()
        orch = MagicMock()
        orch.download.side_effect = UpdateCertificateError("tls broke")
        dialog = UpdateProgressDialog(orch, info)
        qtbot.addWidget(dialog)
        dialog._worker.run()
        assert dialog.certificate_error is True
        assert "tls broke" in (dialog.error_message or "")
        assert dialog.result() == QDialog.DialogCode.Rejected

    def test_cancelled_run_leaves_no_error_message(self, qtbot):
        info = _info()
        orch = MagicMock()
        orch.download.side_effect = UpdateDownloadError("cancelled")
        dialog = UpdateProgressDialog(orch, info)
        qtbot.addWidget(dialog)
        dialog._on_cancel_clicked()
        dialog._worker.run()
        assert dialog.error_message is None
        assert dialog.result() == QDialog.DialogCode.Rejected

    def test_cancel_click_disables_button_and_requests_cancel(self, qtbot):
        info = _info()
        dialog = UpdateProgressDialog(MagicMock(), info)
        qtbot.addWidget(dialog)
        dialog._on_cancel_clicked()
        button = dialog._buttons.button(QDialogButtonBox.StandardButton.Cancel)
        assert button.isEnabled() is False
        assert dialog._worker._cancel_requested is True

    def test_reject_while_running_requests_cancel_instead_of_closing(self, qtbot):
        info = _info()
        dialog = UpdateProgressDialog(MagicMock(), info)
        qtbot.addWidget(dialog)
        dialog._worker.isRunning = lambda: True
        dialog.reject()
        assert dialog._worker._cancel_requested is True
        # The dialog stays open until the worker reports back.
        button = dialog._buttons.button(QDialogButtonBox.StandardButton.Cancel)
        assert button.isEnabled() is False
        assert "Cancelling" in dialog._status.text()

    def test_reject_when_idle_closes_dialog(self, qtbot):
        info = _info()
        dialog = UpdateProgressDialog(MagicMock(), info)
        qtbot.addWidget(dialog)
        dialog.reject()
        assert dialog.result() == QDialog.DialogCode.Rejected
