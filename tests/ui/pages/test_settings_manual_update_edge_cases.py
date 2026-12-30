"""Edge cases for "Install Update from ZIP..." with the **real** ``UpdateApplier``.

Only the process spawn (``_popen``) and the modal dialogs are replaced, so extraction,
layout validation, hashing and the confirmation texts all run for real.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from src import i18n
from src.services.updater import (
    UpdateChannel,
    UpdateInfo,
    UpdateOrchestrator,
    Version,
)
from src.services.updater.apply import UpdateApplier
from tests.services.updater.test_manual_edge_cases import mark_encrypted
from tests.ui.pages.test_settings_manual_update import NO, YES, _Boxes, _sha, _SyncDialog


@pytest.fixture
def spawned():
    return []


@pytest.fixture
def orchestrator(tmp_path, spawned):
    applier = UpdateApplier(
        install_dir=tmp_path / "install",
        staging_root=tmp_path / "staging",
        use_wmi=False,
        use_schtasks=False,
    )
    applier._popen = lambda argv: spawned.append(list(argv))  # type: ignore[method-assign]
    return UpdateOrchestrator(
        Version.coerce("1.0.0"), download_dir=tmp_path / "downloads", applier=applier
    )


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


@pytest.fixture
def romanian():
    previous = i18n.current_language()
    i18n.set_language(i18n.LANGUAGE_RO)
    yield
    i18n.set_language(previous)


def _zip(tmp_path: Path, entries, name="Neloaica-v2.0.0-windows.zip", payload=b"MZ") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for entry in entries:
            archive.writestr(entry, payload)
    return path


# ---------------------------------------------------------------------------
# Real install
# ---------------------------------------------------------------------------


class TestRealInstall:
    def test_wrapper_layout_is_extracted_flattened_and_handed_to_the_helper(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica/Neloaica.exe", "Neloaica/lib/x.dll"])
        boxes._answers = [YES]

        page.install_update_from_archive(path)

        staging = tmp_path / "staging" / "Neloaica-v2.0.0"
        assert (staging / "Neloaica.exe").is_file()
        assert (staging / "lib" / "x.dll").is_file()
        assert not (staging / "Neloaica").exists()
        assert len(spawned) == 1
        app_quit.assert_called_once()
        assert len(boxes.shown) == 1

    def test_corrupt_payload_is_reported_and_the_app_stays_open(
        self, page, boxes, tmp_path, spawned, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica.exe"], payload=b"A" * 64)
        data = bytearray(path.read_bytes())
        data[data.find(b"A" * 64) + 5] ^= 0xFF
        path.write_bytes(bytes(data))
        boxes._answers = [YES, YES]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 2
        assert "install failed" in boxes.shown[1]["text"].lower()
        assert spawned == []
        app_quit.assert_not_called()
        assert "failed" in page.update_status_label.text().lower()

    def test_picking_the_staged_copy_again_after_declining_works(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica.exe"])
        boxes._answers = [NO]
        page.install_update_from_archive(path)
        staged = orchestrator.last_download.path
        assert staged.parent == tmp_path / "downloads"

        boxes._answers = [YES]
        page.install_update_from_archive(staged)

        assert staged.is_file()
        assert len(spawned) == 1
        app_quit.assert_called_once()

    def test_choosing_two_different_versions_in_a_row_keeps_the_last(
        self, page, boxes, orchestrator, tmp_path
    ):
        first = _zip(tmp_path, ["Neloaica.exe"], name="Neloaica-v2.0.0-windows.zip")
        second = _zip(
            tmp_path, ["Neloaica.exe"], name="Neloaica-v2.1.0-windows.zip", payload=b"MZ2"
        )
        boxes._answers = [NO, NO]

        page.install_update_from_archive(first)
        page.install_update_from_archive(second)

        assert str(orchestrator.last_download.info.version) == "2.1.0"
        assert orchestrator.last_download.sha256 == _sha(second)

    def test_unicode_spaces_and_braces_in_the_file_name(
        self, page, boxes, orchestrator, tmp_path, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica.exe"], name="Neloaică {copy} (1) v2.0.0 final.zip")
        boxes._answers = [YES]

        page.install_update_from_archive(path)

        assert len(boxes.shown) == 1
        assert orchestrator.last_download.path.name == "Neloaica-v2.0.0.zip"
        app_quit.assert_called_once()

    def test_a_folder_with_a_long_path_and_spaces(self, page, boxes, tmp_path, app_quit):
        deep = tmp_path / " ".join(["folder with spaces"] * 4) / "și diacritice"
        deep.mkdir(parents=True)
        path = _zip(deep, ["Neloaica.exe"])
        boxes._answers = [YES]

        page.install_update_from_archive(path)

        app_quit.assert_called_once()


# ---------------------------------------------------------------------------
# Rejections that only show up with the real layout rules
# ---------------------------------------------------------------------------


class TestRejectedBeforeAnythingIsCopied:
    def _assert_untouched(self, orchestrator, tmp_path, spawned, app_quit):
        assert orchestrator.last_download is None
        assert not (tmp_path / "downloads").exists() or not list((tmp_path / "downloads").iterdir())
        assert not (tmp_path / "staging").exists()
        assert spawned == []
        app_quit.assert_not_called()

    def test_wrapper_plus_loose_file(self, page, boxes, orchestrator, tmp_path, spawned, app_quit):
        path = _zip(tmp_path, ["Neloaica/Neloaica.exe", "readme.txt"])
        page.install_update_from_archive(path)
        assert "folders are not laid out" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)

    def test_path_traversal(self, page, boxes, orchestrator, tmp_path, spawned, app_quit):
        path = _zip(tmp_path, ["Neloaica.exe", "../evil.dll"])
        page.install_update_from_archive(path)
        assert "outside the install folder" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)
        assert not (tmp_path / "evil.dll").exists()

    def test_encrypted_archive(self, page, boxes, orchestrator, tmp_path, spawned, app_quit):
        path = mark_encrypted(_zip(tmp_path, ["Neloaica.exe"]))
        page.install_update_from_archive(path)
        assert "password protected" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)

    def test_same_version_as_installed(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica.exe"], name="Neloaica-v1.0.0-windows.zip")
        page.install_update_from_archive(path)
        assert "not newer" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)

    def test_older_version_is_never_installed_as_a_downgrade(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        path = _zip(tmp_path, ["Neloaica.exe"], name="Neloaica-v0.9.9-windows.zip")
        page.install_update_from_archive(path)
        assert "not newer" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)

    def test_file_removed_after_being_chosen(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        page.install_update_from_archive(tmp_path / "Neloaica-v2.0.0-windows.zip")
        assert "does not exist" in boxes.shown[0]["text"]
        self._assert_untouched(orchestrator, tmp_path, spawned, app_quit)


# ---------------------------------------------------------------------------
# Verification edge cases
# ---------------------------------------------------------------------------


class TestVerification:
    def _publish(self, orchestrator, version, sha256):
        orchestrator._last_info = UpdateInfo(
            version=Version.coerce(version),
            channel=UpdateChannel.STABLE,
            download_url="https://example.com/x.zip",
            sha256=sha256,
        )

    def test_published_entry_without_a_hash_counts_as_unverified(
        self, page, boxes, orchestrator, tmp_path
    ):
        path = _zip(tmp_path, ["Neloaica.exe"])
        self._publish(orchestrator, "2.0.0", None)
        boxes._answers = [NO]

        page.install_update_from_archive(path)

        assert "authenticity could not be checked" in boxes.shown[0]["text"]
        assert boxes.shown[0]["default"] == NO

    def test_uppercase_published_hash_is_accepted(self, page, boxes, orchestrator, tmp_path):
        path = _zip(tmp_path, ["Neloaica.exe"])
        self._publish(orchestrator, "2.0.0", None)
        orchestrator._last_info = UpdateInfo(
            version=Version.parse("2.0.0"),
            channel=UpdateChannel.STABLE,
            download_url="https://example.com/x.zip",
            sha256=_sha(path).upper(),
        )
        boxes._answers = [NO]

        page.install_update_from_archive(path)

        assert "matches the published release" in boxes.shown[0]["text"]

    def test_a_file_that_changed_since_the_manifest_is_rejected(
        self, page, boxes, orchestrator, tmp_path, spawned, app_quit
    ):
        original = _zip(tmp_path, ["Neloaica.exe"], payload=b"original")
        self._publish(orchestrator, "2.0.0", _sha(original))
        tampered = _zip(tmp_path, ["Neloaica.exe"], payload=b"tampered!")  # same name, new bytes

        page.install_update_from_archive(tampered)

        assert "could not be prepared" in boxes.shown[0]["text"]
        assert spawned == []
        app_quit.assert_not_called()
        assert not list((tmp_path / "downloads").glob("*"))


# ---------------------------------------------------------------------------
# Romanian
# ---------------------------------------------------------------------------


class TestRomanian:
    def _first_text(self, page, boxes, path):
        boxes.shown.clear()
        page.install_update_from_archive(path)
        return boxes.shown[0]["text"]

    def _rejection_cases(self, tmp_path):
        return {
            "missing": tmp_path / "Neloaica-v2.0.0-windows.zip",
            "no_version": _zip(tmp_path, ["Neloaica.exe"], name="update.zip"),
            "not_newer": _zip(tmp_path, ["Neloaica.exe"], name="Neloaica-v1.0.0-windows.zip"),
            "not_zip": _bytes(tmp_path, "Neloaica-v2.0.1-windows.zip", b"nope"),
            "no_executable": _zip(tmp_path, ["readme.txt"], name="Neloaica-v2.0.2-windows.zip"),
            "unsafe_contents": _zip(
                tmp_path, ["Neloaica.exe", "../x"], name="Neloaica-v2.0.3-windows.zip"
            ),
        }

    def test_every_rejection_is_translated_and_fully_formatted(self, page, boxes, tmp_path):
        cases = self._rejection_cases(tmp_path)
        english = {k: self._first_text(page, boxes, p) for k, p in cases.items()}

        i18n.set_language(i18n.LANGUAGE_RO)
        try:
            romanian = {k: self._first_text(page, boxes, p) for k, p in cases.items()}
        finally:
            i18n.set_language(i18n.LANGUAGE_EN)

        for reason, text in romanian.items():
            assert text != english[reason], reason
            assert "{" not in text and "}" not in text, f"{reason}: unformatted placeholder"

    def test_confirmation_texts_are_translated(self, page, boxes, tmp_path, romanian):
        path = _zip(tmp_path, ["Neloaica.exe"])
        boxes._answers = [NO]
        page.install_update_from_archive(path)
        text = boxes.shown[0]["text"]
        assert "Instalezi versiunea" in text
        assert "Autenticitatea" in text
        assert "{" not in text and "}" not in text
        assert _sha(path) in text

    def test_button_and_status_follow_the_language(self, page, boxes, tmp_path, romanian):
        page.install_update_from_archive(tmp_path / "missing-v2.0.0.zip")
        assert "nu a fost acceptat" in page.update_status_label.text()


def _bytes(directory: Path, name: str, payload: bytes) -> Path:
    path = directory / name
    path.write_bytes(payload)
    return path
