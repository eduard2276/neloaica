"""UI tests for the "Install Update from ZIP..." flow and the browser fallback.

A real :class:`UpdateOrchestrator` (downloads into ``tmp_path``, applier
mocked) is used so the staging, hashing and confirmation logic run for
real. Only the modal dialogs are replaced:

* ``UpdateProgressDialog`` becomes a synchronous subclass that runs the
  worker inline instead of on a ``QThread``.
* ``QMessageBox.exec`` / ``QFileDialog.getOpenFileName`` are patched.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from src.services.updater import (
    DownloadResult,
    UpdateApplyError,
    UpdateChannel,
    UpdateInfo,
    UpdateOrchestrator,
    Version,
)
from src.widgets.update_widgets import UpdateProgressDialog

YES = QMessageBox.StandardButton.Yes
NO = QMessageBox.StandardButton.No


class _SyncDialog(UpdateProgressDialog):
    """``UpdateProgressDialog`` that runs its worker inline."""

    def start(self):
        self._worker.run()

    def exec(self):
        return self.result()


class _Boxes:
    """Records every ``QMessageBox`` shown and answers with scripted buttons."""

    def __init__(self, answers):
        self._answers = list(answers)
        self.shown = []

    def __call__(self, box):
        default = box.defaultButton()
        self.shown.append(
            {
                "text": box.text(),
                "icon": box.icon(),
                "default": box.standardButton(default) if default is not None else None,
            }
        )
        return self._answers.pop(0) if self._answers else YES


def _make_zip(directory: Path, version="2.0.0", *, with_exe=True, name=None) -> Path:
    path = directory / (name or f"Neloaica-v{version}-windows.zip")
    with zipfile.ZipFile(path, "w") as archive:
        if with_exe:
            archive.writestr("Neloaica/Neloaica.exe", b"MZ-binary")
        archive.writestr("Neloaica/readme.txt", b"hello")
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def orchestrator(tmp_path):
    orch = UpdateOrchestrator(
        Version.coerce("1.0.0"),
        download_dir=tmp_path / "downloads",
        applier=MagicMock(),
    )
    return orch


@pytest.fixture
def page(qapp, qtbot, orchestrator):
    with (
        patch("src.pages.settings.get_tva", return_value=21.0),
        patch("src.pages.settings.get_receipt_number", return_value=1),
    ):
        from src.pages.settings import SettingsPage

        widget = SettingsPage()
        qtbot.addWidget(widget)
    widget.set_update_orchestrator_factory(lambda: orchestrator)
    widget._orchestrator = orchestrator
    return widget


@pytest.fixture(autouse=True)
def _sync_dialog():
    with patch("src.pages.settings.UpdateProgressDialog", _SyncDialog):
        yield


@pytest.fixture
def boxes():
    recorder = _Boxes([])
    with patch.object(QMessageBox, "exec", autospec=True, side_effect=recorder):
        yield recorder


@pytest.fixture
def app_quit():
    with patch.object(QApplication, "instance") as instance:
        instance.return_value = MagicMock()
        yield instance.return_value.quit


# ---------------------------------------------------------------------------
# Button / file chooser
# ---------------------------------------------------------------------------


class TestButtonAndChooser:
    def test_button_exists_and_is_labelled(self, page):
        assert page.install_zip_button is not None
        assert "ZIP" in page.install_zip_button.text()
        assert page.install_zip_button.toolTip()

    def test_click_opens_chooser(self, page):
        with patch.object(QFileDialog, "getOpenFileName", return_value=("", "")) as chooser:
            page.install_zip_button.click()
        chooser.assert_called_once()

    def test_cancelled_chooser_does_nothing(self, page, boxes):
        with (
            patch.object(QFileDialog, "getOpenFileName", return_value=("", "")),
            patch.object(page, "install_update_from_archive") as install,
        ):
            page.on_install_from_zip_clicked()
        install.assert_not_called()
        assert boxes.shown == []

    def test_chosen_file_is_installed(self, page, tmp_path):
        chosen = tmp_path / "Neloaica-v2.0.0-windows.zip"
        with (
            patch.object(QFileDialog, "getOpenFileName", return_value=(str(chosen), "")),
            patch.object(page, "install_update_from_archive") as install,
        ):
            page.on_install_from_zip_clicked()
        install.assert_called_once_with(chosen)

    def test_chooser_is_restricted_to_zip(self, page):
        with patch.object(QFileDialog, "getOpenFileName", return_value=("", "")) as chooser:
            page.on_install_from_zip_clicked()
        assert "*.zip" in chooser.call_args.args[3]


# ---------------------------------------------------------------------------
# Rejected files
# ---------------------------------------------------------------------------


class TestRejectedArchives:
    def _assert_rejected(self, page, boxes, orchestrator, needle):
        assert len(boxes.shown) == 1
        assert needle in boxes.shown[0]["text"]
        orchestrator._applier.apply.assert_not_called()
        assert orchestrator.last_download is None

    def test_missing_file(self, page, boxes, orchestrator, tmp_path):
        page.install_update_from_archive(tmp_path / "Neloaica-v2.0.0.zip")
        self._assert_rejected(page, boxes, orchestrator, "does not exist")

    def test_name_without_version(self, page, boxes, orchestrator, tmp_path):
        path = _make_zip(tmp_path, name="update.zip")
        page.install_update_from_archive(path)
        self._assert_rejected(page, boxes, orchestrator, "update.zip")

    def test_not_newer(self, page, boxes, orchestrator, tmp_path):
        path = _make_zip(tmp_path, "1.0.0")
        page.install_update_from_archive(path)
        self._assert_rejected(page, boxes, orchestrator, "not newer")

    def test_not_a_zip(self, page, boxes, orchestrator, tmp_path):
        path = tmp_path / "Neloaica-v2.0.0.zip"
        path.write_bytes(b"this is not a zip")
        page.install_update_from_archive(path)
        self._assert_rejected(page, boxes, orchestrator, "not a valid ZIP")

    def test_zip_without_executable(self, page, boxes, orchestrator, tmp_path):
        path = _make_zip(tmp_path, with_exe=False)
        page.install_update_from_archive(path)
        self._assert_rejected(page, boxes, orchestrator, "Neloaica.exe")

    def test_rejection_sets_status(self, page, boxes, tmp_path):
        page.install_update_from_archive(tmp_path / "missing-v2.0.0.zip")
        assert "not accepted" in page.update_status_label.text()


# ---------------------------------------------------------------------------
# Accepted files
# ---------------------------------------------------------------------------


class TestVerifiedInstall:
    def _publish(self, orchestrator, path, version="2.0.0", sha=None):
        orchestrator._last_info = UpdateInfo(
            version=Version.coerce(version),
            channel=UpdateChannel.STABLE,
            download_url="https://example.com/x.zip",
            sha256=sha if sha is not None else _sha(path),
        )

    def test_matching_hash_installs_and_quits(self, page, boxes, orchestrator, tmp_path, app_quit):
        path = _make_zip(tmp_path)
        self._publish(orchestrator, path)
        boxes._answers = [YES]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 1
        assert "matches the published release" in boxes.shown[0]["text"]
        assert _sha(path) in boxes.shown[0]["text"]
        assert boxes.shown[0]["icon"] == QMessageBox.Icon.Question
        assert boxes.shown[0]["default"] == YES
        orchestrator._applier.apply.assert_called_once()
        staged, info = orchestrator._applier.apply.call_args.args
        assert staged.name == "Neloaica-v2.0.0.zip"
        assert staged.parent == tmp_path / "downloads"
        assert str(info.version) == "2.0.0"
        app_quit.assert_called_once()

    def test_hash_mismatch_blocks_install(self, page, boxes, orchestrator, tmp_path, app_quit):
        path = _make_zip(tmp_path)
        self._publish(orchestrator, path, sha="0" * 64)

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 1
        assert "could not be prepared" in boxes.shown[0]["text"]
        orchestrator._applier.apply.assert_not_called()
        app_quit.assert_not_called()
        assert "could not be prepared" in page.update_status_label.text()
        # The mismatching copy must not linger in the downloads folder.
        leftovers = (
            list((tmp_path / "downloads").glob("*")) if (tmp_path / "downloads").exists() else []
        )
        assert leftovers == []

    def test_manifest_for_other_version_is_not_used(
        self, page, boxes, orchestrator, tmp_path, app_quit
    ):
        path = _make_zip(tmp_path, "2.0.0")
        # The published hash is for 3.0.0, so it says nothing about this file.
        self._publish(orchestrator, path, version="3.0.0", sha="0" * 64)
        boxes._answers = [NO]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 1
        assert "authenticity could not be checked" in boxes.shown[0]["text"]
        app_quit.assert_not_called()


class TestUnverifiedInstall:
    def test_warns_and_defaults_to_no(self, page, boxes, orchestrator, tmp_path, app_quit):
        path = _make_zip(tmp_path)
        boxes._answers = [NO]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 1
        shown = boxes.shown[0]
        assert "authenticity could not be checked" in shown["text"]
        assert _sha(path) in shown["text"]
        assert shown["icon"] == QMessageBox.Icon.Warning
        assert shown["default"] == NO
        orchestrator._applier.apply.assert_not_called()
        app_quit.assert_not_called()

    def test_declining_leaves_file_staged_with_status(
        self, page, boxes, orchestrator, tmp_path, app_quit
    ):
        path = _make_zip(tmp_path)
        boxes._answers = [NO]

        page.install_update_from_archive(path)

        staged = tmp_path / "downloads" / "Neloaica-v2.0.0.zip"
        assert staged.is_file()
        assert str(staged) in page.update_status_label.text()
        assert orchestrator.last_download.path == staged

    def test_accepting_installs_and_quits(self, page, boxes, orchestrator, tmp_path, app_quit):
        path = _make_zip(tmp_path)
        boxes._answers = [YES]

        page.install_update_from_archive(path)

        orchestrator._applier.apply.assert_called_once()
        app_quit.assert_called_once()

    def test_source_file_is_left_untouched(self, page, boxes, tmp_path):
        path = _make_zip(tmp_path)
        before = path.read_bytes()
        boxes._answers = [NO]
        page.install_update_from_archive(path)
        assert path.read_bytes() == before

    def test_apply_failure_is_reported_and_app_stays_open(
        self, page, boxes, orchestrator, tmp_path, app_quit
    ):
        path = _make_zip(tmp_path)
        orchestrator._applier.apply.side_effect = UpdateApplyError("disk full")
        boxes._answers = [YES, YES]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 2
        assert "disk full" in boxes.shown[1]["text"]
        assert "failed" in page.update_status_label.text().lower()
        app_quit.assert_not_called()


class TestCancelledPreparation:
    def test_cancel_sets_status_without_error_box(self, page, boxes, orchestrator, tmp_path):
        path = _make_zip(tmp_path)
        fake = MagicMock()
        fake.exec.return_value = QDialog.DialogCode.Rejected
        fake.download_result = None
        fake.error_message = None
        with patch("src.pages.settings.UpdateProgressDialog", return_value=fake) as dialog:
            page.install_update_from_archive(path)

        assert dialog.call_args.kwargs["local_archive"] == path
        assert "cancelled" in page.update_status_label.text().lower()
        assert boxes.shown == []
        orchestrator._applier.apply.assert_not_called()

    def test_dialog_receives_local_file_info(self, page, orchestrator, tmp_path):
        path = _make_zip(tmp_path)
        fake = MagicMock()
        fake.exec.return_value = QDialog.DialogCode.Rejected
        fake.error_message = None
        with patch("src.pages.settings.UpdateProgressDialog", return_value=fake) as dialog:
            page.install_update_from_archive(path)
        info = dialog.call_args.args[1]
        assert str(info.version) == "2.0.0"
        assert info.sha256 is None
        assert info.download_url.startswith("file:")


class TestOrchestratorCreation:
    def test_orchestrator_is_built_lazily(self, qapp, qtbot, orchestrator, tmp_path):
        with (
            patch("src.pages.settings.get_tva", return_value=21.0),
            patch("src.pages.settings.get_receipt_number", return_value=1),
        ):
            from src.pages.settings import SettingsPage

            widget = SettingsPage()
            qtbot.addWidget(widget)
        widget.set_update_orchestrator_factory(lambda: orchestrator)
        assert widget._orchestrator is None
        with patch.object(QMessageBox, "exec", return_value=YES):
            widget.install_update_from_archive(tmp_path / "Neloaica-v2.0.0.zip")
        assert widget._orchestrator is orchestrator


# ---------------------------------------------------------------------------
# Browser fallback guards (``_start_browser_download``)
# ---------------------------------------------------------------------------


def _browser_info(**overrides):
    # Built directly (not via the manifest parser, which already rejects a
    # malformed digest) so the page's own defensive checks are exercised.
    fields = {
        "version": Version.coerce("9.9.9"),
        "channel": UpdateChannel.STABLE,
        "download_url": "https://example.com/Neloaica-v9.9.9-windows.zip",
        "sha256": "a" * 64,
        **overrides,
    }
    return UpdateInfo(**fields)


class TestBrowserFallbackGuards:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"sha256": None},
            {"sha256": "z" * 64},
            {"sha256": "a" * 63},
            {"download_url": "http://example.com/Neloaica-v9.9.9-windows.zip"},
            {"download_url": "https://example.com/Neloaica-v9.9.9-windows.exe"},
        ],
    )
    def test_unsafe_info_is_refused_without_opening_browser(self, page, tmp_path, overrides):
        info = _browser_info(**overrides)
        with (
            patch("src.pages.settings.QStandardPaths.writableLocation", return_value=str(tmp_path)),
            patch("src.pages.settings.QDesktopServices.openUrl", return_value=True) as open_url,
        ):
            assert page._start_browser_download(info) is False
        open_url.assert_not_called()

    def test_missing_downloads_folder_is_refused(self, page):
        with (
            patch("src.pages.settings.QStandardPaths.writableLocation", return_value=""),
            patch("src.pages.settings.QDesktopServices.openUrl", return_value=True) as open_url,
        ):
            assert page._start_browser_download(_browser_info()) is False
        open_url.assert_not_called()

    def test_browser_that_cannot_be_opened_is_refused(self, page, tmp_path):
        with (
            patch("src.pages.settings.QStandardPaths.writableLocation", return_value=str(tmp_path)),
            patch("src.pages.settings.QDesktopServices.openUrl", return_value=False),
        ):
            assert page._start_browser_download(_browser_info()) is False

    def test_failure_message_points_to_manual_install(self, page, boxes, tmp_path):
        fake = MagicMock()
        fake.exec.return_value = QDialog.DialogCode.Rejected
        fake.download_result = None
        fake.error_message = "timed out"
        with (
            patch("src.pages.settings.UpdateProgressDialog", return_value=fake),
            patch("src.pages.settings.QStandardPaths.writableLocation", return_value=str(tmp_path)),
            patch("src.pages.settings.QDesktopServices.openUrl", return_value=True),
        ):
            assert page._start_browser_download(_browser_info()) is True
        assert "timed out" in boxes.shown[0]["text"]
        assert "Install Update from ZIP" in boxes.shown[0]["text"]

    def test_user_cancel_while_waiting_reports_cancelled(self, page, boxes, tmp_path):
        fake = MagicMock()
        fake.exec.return_value = QDialog.DialogCode.Rejected
        fake.download_result = None
        fake.error_message = None
        with (
            patch("src.pages.settings.UpdateProgressDialog", return_value=fake),
            patch("src.pages.settings.QStandardPaths.writableLocation", return_value=str(tmp_path)),
            patch("src.pages.settings.QDesktopServices.openUrl", return_value=True),
        ):
            assert page._start_browser_download(_browser_info()) is True
        assert "cancelled" in page.update_status_label.text().lower()
        assert boxes.shown == []


def test_download_result_type_is_exported():
    # Guards the public import used by the page tests above.
    assert DownloadResult is not None
