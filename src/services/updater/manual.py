"""Pre-flight checks for an update ZIP the user downloaded by hand.

When the in-app download cannot work (corporate proxy, TLS inspection, no browser
fallback) the user can fetch the release ZIP from GitHub on their own and point the
app at it. Before anything is copied or extracted this module answers: is the file
plausible, and which version is it?

Checks, in order (each failure raises :class:`ManualArchiveError` with a stable
``reason`` code so the UI can show a translated message):

``missing``        the path is not a readable file
``no_version``     the file name does not contain ``X.Y.Z`` (keep the original name)
``not_newer``      the version is not newer than the running one (no silent downgrade)
``not_zip``        the file is not a ZIP archive
``unsafe_contents`` password-protected entries, or entries that would be written outside
                   the install folder (absolute paths, drive letters, ``..``)
``no_executable``  the archive does not contain ``Neloaica.exe`` at its root, or as the
                   only content of a single top-level wrapper folder (the two layouts the
                   applier accepts)

Authenticity is *not* decided here: the caller compares the SHA-256 of the staged copy
with the release manifest when the manifest is known.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from .apply import DEFAULT_EXECUTABLE_NAME
from .schema import UpdateDownloadError
from .version import Version

# ``Neloaica-v1.0.16-windows.zip``, ``Neloaica-v1.0.16-windows (1).zip``, ``neloaica_1.0.16.zip``
_VERSION_IN_NAME = re.compile(r"(?:^|[^\d.])v?(\d+\.\d+\.\d+)(?!\d)(?!\.\d)", re.IGNORECASE)
# A ``v`` right before the number wins, so a date like ``2026.12.30`` in the name is not
# mistaken for the version in ``Neloaica-2026.12.30-v2.0.0.zip``.
_V_VERSION_IN_NAME = re.compile(r"(?:^|[^A-Za-z0-9.])v(\d+\.\d+\.\d+)(?!\d)(?!\.\d)", re.IGNORECASE)
_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")


class ManualArchiveError(UpdateDownloadError):
    """The chosen file cannot be used as an update; ``reason`` says why."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ManualArchive:
    """A user-chosen ZIP that passed the pre-flight checks."""

    path: Path
    version: Version


def version_from_archive_name(name: str) -> Version | None:
    """Return the ``X.Y.Z`` version found in a file name, or ``None``."""
    match = _V_VERSION_IN_NAME.search(name) or _VERSION_IN_NAME.search(name)
    if match is None:
        return None
    return Version.parse(match.group(1))


def _split(entry_name: str) -> list[str]:
    return [part for part in entry_name.replace("\\", "/").split("/") if part]


def _is_unsafe(info: zipfile.ZipInfo) -> bool:
    """Password-protected, absolute, drive-lettered or ``..`` entries cannot be installed."""
    name = info.filename.replace("\\", "/")
    return (
        bool(info.flag_bits & 0x1)
        or name.startswith("/")
        or _DRIVE_PREFIX.match(name) is not None
        or ".." in _split(name)
    )


def _has_installable_layout(archive: zipfile.ZipFile, executable_name: str) -> bool:
    """Mirror ``UpdateApplier._validate_staged_tree`` so nothing passes here that fails there.

    The applier accepts the executable at the root of the archive, or inside the one and
    only top-level folder (which it then flattens). Extra top-level files or folders next
    to a wrapper folder make it refuse the update.
    """
    wanted = executable_name.lower()
    files = [_split(info.filename) for info in archive.infolist() if not info.is_dir()]
    if any(len(parts) == 1 and parts[0].lower() == wanted for parts in files):
        return True

    top_level = {parts[0].lower() for parts in map(_split, archive.namelist()) if parts}
    if len(top_level) != 1:
        return False
    (only,) = top_level
    return any(len(p) == 2 and p[0].lower() == only and p[1].lower() == wanted for p in files)


def inspect_manual_archive(
    path: Union[str, Path],
    current_version: Version,
    *,
    executable_name: str = DEFAULT_EXECUTABLE_NAME,
) -> ManualArchive:
    """Validate a hand-downloaded update ZIP and return its version."""
    path = Path(path)
    if not path.is_file():
        raise ManualArchiveError("missing", f"The update file does not exist: {path}")

    version = version_from_archive_name(path.name)
    if version is None:
        raise ManualArchiveError(
            "no_version",
            f"Cannot read the version from the file name {path.name!r}. "
            "Keep the original name, e.g. Neloaica-v1.2.3-windows.zip.",
        )
    if not version.is_newer_than(current_version):
        raise ManualArchiveError(
            "not_newer",
            f"Version {version} is not newer than the installed version {current_version}.",
        )

    try:
        if not zipfile.is_zipfile(path):
            raise ManualArchiveError("not_zip", f"{path.name} is not a ZIP archive.")
        with zipfile.ZipFile(path) as archive:
            unsafe = any(_is_unsafe(info) for info in archive.infolist())
            has_executable = not unsafe and _has_installable_layout(archive, executable_name)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ManualArchiveError("not_zip", f"{path.name} cannot be read as a ZIP: {exc}") from exc
    if unsafe:
        raise ManualArchiveError(
            "unsafe_contents",
            f"{path.name} is password protected or has entries outside the install folder.",
        )
    if not has_executable:
        raise ManualArchiveError(
            "no_executable", f"{path.name} does not contain {executable_name}."
        )

    return ManualArchive(path=path, version=version)


__all__ = [
    "ManualArchive",
    "ManualArchiveError",
    "inspect_manual_archive",
    "version_from_archive_name",
]
