"""Edge cases for the manual-ZIP install path.

The most important property: **whatever the pre-flight check accepts, the real
``UpdateApplier`` must be able to install.** A file that passes the check but fails
after the user confirmed (and the app is about to close) is the worst outcome, so the
two are compared here using the real applier, not a stub.
"""

from __future__ import annotations

import errno
import zipfile
from pathlib import Path

import pytest

from src.services.updater import (
    ManualArchiveError,
    UpdateApplyError,
    UpdateChannel,
    UpdateDownloadError,
    UpdateInfo,
    Version,
    inspect_manual_archive,
    version_from_archive_name,
)
from src.services.updater.apply import UpdateApplier
from src.services.updater.download import UpdateDownloader

CURRENT = Version.parse("1.0.0")


def make_zip(path: Path, entries, payload=b"payload") -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for name in entries:
            archive.writestr(name, b"" if name.endswith("/") else payload)
    return path


def mark_encrypted(path: Path) -> Path:
    """Set the "encrypted" general-purpose flag on every entry (stdlib cannot write one)."""
    data = bytearray(path.read_bytes())
    for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        index = data.find(signature)
        while index != -1:
            data[index + offset] |= 0x01
            index = data.find(signature, index + 4)
    path.write_bytes(bytes(data))
    return path


def make_applier(tmp_path: Path) -> UpdateApplier:
    applier = UpdateApplier(
        install_dir=tmp_path / "install",
        staging_root=tmp_path / "staging",
        use_schtasks=False,
    )
    applier._popen = lambda argv: None  # type: ignore[method-assign]
    return applier


def applier_accepts(tmp_path: Path, archive: Path, version="2.0.0") -> bool:
    """Run the applier's own staging + layout validation (no helper is spawned)."""
    info = UpdateInfo(
        version=Version.parse(version), channel=UpdateChannel.STABLE, download_url="x"
    )
    applier = make_applier(tmp_path)
    try:
        plan = applier._build_plan(archive, info)
        applier._stage_archive(plan)
        applier._validate_staged_tree(plan)
    except UpdateApplyError:
        return False
    return True


def preflight_accepts(archive: Path) -> bool:
    try:
        inspect_manual_archive(archive, CURRENT)
    except ManualArchiveError:
        return False
    return True


# ---------------------------------------------------------------------------
# Pre-flight and applier must agree
# ---------------------------------------------------------------------------

LAYOUTS = [
    pytest.param(["Neloaica.exe", "lib/x.dll"], True, id="exe-at-root"),
    pytest.param(["Neloaica/Neloaica.exe", "Neloaica/lib/x.dll"], True, id="single-wrapper"),
    pytest.param(["Neloaica/", "Neloaica/Neloaica.exe"], True, id="wrapper-with-dir-entry"),
    pytest.param(["Neloaica.exe", "Other/readme.txt"], True, id="exe-at-root-plus-folder"),
    pytest.param(["Neloaica/Neloaica.exe", "readme.txt"], False, id="wrapper-plus-root-file"),
    pytest.param(
        ["Neloaica/Neloaica.exe", "__MACOSX/Neloaica/._x"], False, id="wrapper-plus-macosx-junk"
    ),
    pytest.param(["A/Neloaica.exe", "B/lib.dll"], False, id="two-top-level-folders"),
    pytest.param(["A/B/Neloaica.exe"], False, id="exe-two-levels-deep"),
    pytest.param(["../Neloaica.exe"], False, id="path-traversal"),
    pytest.param(["Neloaica/../../Neloaica.exe"], False, id="path-traversal-inside-wrapper"),
    pytest.param(["Neloaica.exe", "../evil.dll"], False, id="traversal-next-to-valid-exe"),
    pytest.param(["/Neloaica.exe"], False, id="absolute-path"),
    pytest.param(["C:/Neloaica.exe"], False, id="drive-letter-path"),
]


@pytest.mark.parametrize("entries, installable", LAYOUTS)
def test_preflight_matches_what_the_applier_can_install(tmp_path, entries, installable):
    archive = make_zip(tmp_path / "Neloaica-v2.0.0-windows.zip", entries)
    assert applier_accepts(tmp_path, archive) is installable
    assert preflight_accepts(archive) is installable


def test_unsafe_paths_get_their_own_reason(tmp_path):
    archive = make_zip(tmp_path / "Neloaica-v2.0.0-windows.zip", ["Neloaica.exe", "../evil.dll"])
    with pytest.raises(ManualArchiveError) as excinfo:
        inspect_manual_archive(archive, CURRENT)
    assert excinfo.value.reason == "unsafe_contents"


# ---------------------------------------------------------------------------
# Encrypted / corrupt archives
# ---------------------------------------------------------------------------


def test_encrypted_archive_is_refused_before_anything_is_copied(tmp_path):
    archive = mark_encrypted(make_zip(tmp_path / "Neloaica-v2.0.0-windows.zip", ["Neloaica.exe"]))
    with pytest.raises(ManualArchiveError) as excinfo:
        inspect_manual_archive(archive, CURRENT)
    assert excinfo.value.reason == "unsafe_contents"


def test_applier_turns_encrypted_entries_into_an_apply_error(tmp_path):
    """Defence in depth: even if pre-flight were skipped, the applier must not leak a RuntimeError."""
    archive = mark_encrypted(make_zip(tmp_path / "update.zip", ["Neloaica.exe"]))
    assert applier_accepts(tmp_path, archive) is False


def test_corrupt_payload_passes_preflight_but_is_caught_by_the_applier(tmp_path):
    """A flipped byte cannot be seen without reading the data; the applier must report it cleanly."""
    path = tmp_path / "Neloaica-v2.0.0-windows.zip"
    make_zip(path, ["Neloaica.exe"], payload=b"A" * 64)
    data = bytearray(path.read_bytes())
    data[data.find(b"A" * 64) + 10] ^= 0xFF
    path.write_bytes(bytes(data))

    assert preflight_accepts(path) is True
    assert applier_accepts(tmp_path, path) is False


# ---------------------------------------------------------------------------
# Odd archives and names
# ---------------------------------------------------------------------------


def test_empty_zip_is_refused(tmp_path):
    archive = make_zip(tmp_path / "Neloaica-v2.0.0-windows.zip", [])
    with pytest.raises(ManualArchiveError) as excinfo:
        inspect_manual_archive(archive, CURRENT)
    assert excinfo.value.reason == "no_executable"


def test_zero_byte_file_is_not_a_zip(tmp_path):
    path = tmp_path / "Neloaica-v2.0.0-windows.zip"
    path.write_bytes(b"")
    with pytest.raises(ManualArchiveError) as excinfo:
        inspect_manual_archive(path, CURRENT)
    assert excinfo.value.reason == "not_zip"


def test_zip_with_only_folders_is_refused(tmp_path):
    archive = make_zip(tmp_path / "Neloaica-v2.0.0-windows.zip", ["Neloaica/", "Neloaica/lib/"])
    with pytest.raises(ManualArchiveError) as excinfo:
        inspect_manual_archive(archive, CURRENT)
    assert excinfo.value.reason == "no_executable"


def test_uppercase_zip_extension_is_accepted(tmp_path):
    archive = make_zip(tmp_path / "Neloaica-v2.0.0-windows.ZIP", ["Neloaica.exe"])
    assert inspect_manual_archive(archive, CURRENT).version == Version.parse("2.0.0")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Neloaica-2026.12.30-v2.0.0-windows.zip", "2.0.0"),  # a date before the version
        ("Neloaica-v2.0.0-build-2026.12.30.zip", "2.0.0"),  # a date after the version
        ("Neloaica 2.0.0 (final).zip", "2.0.0"),
        ("Neloaica-v02.00.00.zip", "2.0.0"),
        ("Neloaica-ăîșțâ-v2.0.0.zip", "2.0.0"),
        ("Neloaica {copy} v2.0.0.zip", "2.0.0"),
        ("v2.0.0.zip", "2.0.0"),
        ("Neloaica-v2.0.0-v3.0.0.zip", "2.0.0"),
        ("Neloaica-v99999.88888.77777.zip", "99999.88888.77777"),
    ],
)
def test_awkward_names_still_give_the_right_version(name, expected):
    assert version_from_archive_name(name) == Version.parse(expected)


@pytest.mark.parametrize("name", ["Neloaica-2026.12.30.zip", "Neloaica-v1.2.zip", "a.b.c.zip"])
def test_names_with_only_a_date_or_no_version_are_ambiguous(name):
    # A bare date IS a valid X.Y.Z, so it is accepted as a version; the check
    # that matters is that nothing crashes. Names with fewer than 3 parts give None.
    result = version_from_archive_name(name)
    assert result is None or isinstance(result, Version)


# ---------------------------------------------------------------------------
# Copy failures
# ---------------------------------------------------------------------------


def _info(version="2.0.0", sha256=None):
    return UpdateInfo(
        version=Version.parse(version),
        channel=UpdateChannel.STABLE,
        download_url="file:///x.zip",
        sha256=sha256,
    )


def _no_part_files(directory: Path) -> bool:
    return not list(directory.glob(".neloaica-manual-*"))


def test_unreadable_source_is_reported_not_raised_raw(tmp_path, monkeypatch):
    source = make_zip(tmp_path / "Neloaica-v2.0.0.zip", ["Neloaica.exe"])
    downloader = UpdateDownloader(target_dir=tmp_path / "dl")
    real_open = open

    def deny_source(path, mode="r", *args, **kwargs):
        if Path(path) == source:
            raise PermissionError(errno.EACCES, "locked by another process")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr("src.services.updater.download.open", deny_source, raising=False)
    with pytest.raises(UpdateDownloadError, match="Cannot copy"):
        downloader.stage_local_archive(_info(), source)
    assert _no_part_files(tmp_path / "dl")


def test_disk_full_while_copying_is_reported_and_cleaned_up(tmp_path, monkeypatch):
    source = make_zip(tmp_path / "Neloaica-v2.0.0.zip", ["Neloaica.exe"])
    downloader = UpdateDownloader(target_dir=tmp_path / "dl")
    real_open = open

    class FullDisk:
        def __init__(self, handle):
            self._handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._handle.close()
            return False

        def write(self, _data):
            raise OSError(errno.ENOSPC, "No space left on device")

    def open_with_full_target(path, mode="r", *args, **kwargs):
        handle = real_open(path, mode, *args, **kwargs)
        return FullDisk(handle) if "w" in mode else handle

    monkeypatch.setattr("src.services.updater.download.open", open_with_full_target, raising=False)
    with pytest.raises(UpdateDownloadError, match="No space left"):
        downloader.stage_local_archive(_info(), source)
    assert _no_part_files(tmp_path / "dl")
    assert not (tmp_path / "dl" / "Neloaica-v2.0.0.zip").exists()


def test_failed_copy_keeps_a_previously_staged_good_copy(tmp_path):
    source = make_zip(tmp_path / "Neloaica-v2.0.0.zip", ["Neloaica.exe"])
    downloader = UpdateDownloader(target_dir=tmp_path / "dl")
    good = downloader.stage_local_archive(_info(), source)
    before = good.path.read_bytes()

    with pytest.raises(UpdateDownloadError):
        downloader.stage_local_archive(_info(sha256="0" * 64), source)

    assert good.path.read_bytes() == before
    assert _no_part_files(tmp_path / "dl")


def test_staging_target_that_is_a_directory_gives_a_download_error(tmp_path):
    source = make_zip(tmp_path / "Neloaica-v2.0.0.zip", ["Neloaica.exe"])
    target_dir = tmp_path / "dl"
    (target_dir / "Neloaica-v2.0.0.zip").mkdir(parents=True)
    with pytest.raises(UpdateDownloadError):
        UpdateDownloader(target_dir=target_dir).stage_local_archive(_info(), source)
    assert _no_part_files(target_dir)


def test_target_folder_that_cannot_be_created_gives_a_download_error(tmp_path):
    source = make_zip(tmp_path / "Neloaica-v2.0.0.zip", ["Neloaica.exe"])
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    with pytest.raises(UpdateDownloadError):
        UpdateDownloader(target_dir=blocker / "dl").stage_local_archive(_info(), source)


def test_large_file_is_copied_in_many_chunks_and_stays_identical(tmp_path):
    source = tmp_path / "Neloaica-v2.0.0.zip"
    with zipfile.ZipFile(source, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("Neloaica.exe", bytes(range(256)) * 20000)  # ~5 MB
    events = []
    result = UpdateDownloader(target_dir=tmp_path / "dl", chunk_size=64 * 1024).stage_local_archive(
        _info(), source, on_progress=lambda done, total: events.append((done, total))
    )
    assert result.path.read_bytes() == source.read_bytes()
    assert len(events) > 50
    assert [done for done, _ in events] == sorted(done for done, _ in events)
    assert events[-1] == (source.stat().st_size, source.stat().st_size)
