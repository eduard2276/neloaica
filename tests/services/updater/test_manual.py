"""Tests for ``src/services/updater/manual.py`` (hand-downloaded update ZIPs)."""

from __future__ import annotations

import zipfile

import pytest

from src.services.updater import (
    ManualArchiveError,
    Version,
    inspect_manual_archive,
    version_from_archive_name,
)

CURRENT = Version.parse("1.0.15")


def make_zip(path, entries=("Neloaica.exe",)):
    with zipfile.ZipFile(path, "w") as archive:
        for name in entries:
            archive.writestr(name, b"payload")
    return path


# ---------------------------------------------------------------------------
# version_from_archive_name
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Neloaica-v1.0.16-windows.zip", "1.0.16"),
        ("Neloaica-v1.0.16-windows (1).zip", "1.0.16"),
        ("Neloaica-v1.0.16-windows(2).zip", "1.0.16"),
        ("neloaica_1.2.3.zip", "1.2.3"),
        ("Neloaica-v10.20.30.zip", "10.20.30"),
        ("NELOAICA-V2.0.0-WINDOWS.ZIP", "2.0.0"),
        ("Neloaica-v1.0.16.zip", "1.0.16"),
    ],
)
def test_version_is_read_from_the_file_name(name, expected):
    assert version_from_archive_name(name) == Version.parse(expected)


@pytest.mark.parametrize(
    "name",
    [
        "update.zip",
        "Neloaica-windows.zip",
        "Neloaica-v1.0.zip",
        "Neloaica-v1.2.3.4.zip",
        "download (3).zip",
        "",
    ],
)
def test_names_without_a_clean_version_give_none(name):
    assert version_from_archive_name(name) is None


# ---------------------------------------------------------------------------
# inspect_manual_archive
# ---------------------------------------------------------------------------


class TestInspectManualArchive:
    def test_valid_archive_with_executable_at_the_root(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16-windows.zip")
        result = inspect_manual_archive(archive, CURRENT)
        assert result.path == archive
        assert result.version == Version.parse("1.0.16")

    def test_valid_archive_with_one_wrapper_folder(self, tmp_path):
        archive = make_zip(
            tmp_path / "Neloaica-v1.0.16-windows.zip",
            ("Neloaica/Neloaica.exe", "Neloaica/_internal/base.dll"),
        )
        assert inspect_manual_archive(archive, CURRENT).version == Version.parse("1.0.16")

    def test_executable_name_is_case_insensitive_and_accepts_backslashes(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip", ("Neloaica\\NELOAICA.EXE",))
        assert inspect_manual_archive(archive, CURRENT).path == archive

    def test_accepts_a_string_path(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip")
        assert inspect_manual_archive(str(archive), CURRENT).path == archive

    def test_missing_file(self, tmp_path):
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(tmp_path / "Neloaica-v1.0.16.zip", CURRENT)
        assert caught.value.reason == "missing"

    def test_directory_is_not_a_file(self, tmp_path):
        folder = tmp_path / "Neloaica-v1.0.16.zip"
        folder.mkdir()
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(folder, CURRENT)
        assert caught.value.reason == "missing"

    def test_name_without_version(self, tmp_path):
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(make_zip(tmp_path / "update.zip"), CURRENT)
        assert caught.value.reason == "no_version"

    @pytest.mark.parametrize("name", ["Neloaica-v1.0.15.zip", "Neloaica-v1.0.14.zip"])
    def test_same_or_older_version_is_refused(self, tmp_path, name):
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(make_zip(tmp_path / name), CURRENT)
        assert caught.value.reason == "not_newer"

    def test_not_a_zip(self, tmp_path):
        fake = tmp_path / "Neloaica-v1.0.16.zip"
        fake.write_bytes(b"this is not a zip file")
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(fake, CURRENT)
        assert caught.value.reason == "not_zip"

    def test_truncated_zip(self, tmp_path):
        good = make_zip(tmp_path / "good.zip")
        broken = tmp_path / "Neloaica-v1.0.16.zip"
        broken.write_bytes(good.read_bytes()[:20])
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(broken, CURRENT)
        assert caught.value.reason == "not_zip"

    def test_zip_without_the_executable(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip", ("readme.txt", "data/info.json"))
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(archive, CURRENT)
        assert caught.value.reason == "no_executable"

    def test_executable_buried_too_deep_is_refused(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip", ("a/b/Neloaica.exe",))
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(archive, CURRENT)
        assert caught.value.reason == "no_executable"

    def test_a_folder_named_like_the_executable_does_not_count(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip", ("Neloaica.exe/",))
        with pytest.raises(ManualArchiveError) as caught:
            inspect_manual_archive(archive, CURRENT)
        assert caught.value.reason == "no_executable"

    def test_custom_executable_name(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip", ("Other.exe",))
        assert inspect_manual_archive(archive, CURRENT, executable_name="Other.exe").path == archive

    def test_errors_are_download_errors_so_workers_handle_them(self, tmp_path):
        from src.services.updater import UpdateDownloadError

        with pytest.raises(UpdateDownloadError):
            inspect_manual_archive(tmp_path / "missing.zip", CURRENT)

    def test_inspection_never_modifies_the_file(self, tmp_path):
        archive = make_zip(tmp_path / "Neloaica-v1.0.16.zip")
        before = archive.read_bytes()
        inspect_manual_archive(archive, CURRENT)
        assert archive.read_bytes() == before
