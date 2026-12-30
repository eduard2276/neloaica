"""Local-archive staging (manual install) and extra coverage for the browser fallback."""

from __future__ import annotations

import dataclasses
import os
import threading
import time
from unittest.mock import MagicMock
from urllib.error import URLError

import pytest

from src.services.updater import (
    UpdateDownloader,
    UpdateDownloadError,
    UpdateOrchestrator,
    Version,
)
from src.services.updater.download import UpdateCertificateError
from tests.services.updater.test_download import (
    _info,
    _make_opener,
    _opener_raising,
    _sha256_of,
)

PAYLOAD = b"release bytes " * 50


def local_info(source, *, sha256="auto"):
    """UpdateInfo as the Settings page builds it for a hand-downloaded file."""
    digest = _sha256_of(PAYLOAD) if sha256 == "auto" else sha256
    return _info("2.0.0", sha256=digest, url=source.resolve().as_uri())


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "Downloads" / "Neloaica-v2.0.0-windows.zip"
    path.parent.mkdir()
    path.write_bytes(PAYLOAD)
    return path


# ===========================================================================
# stage_local_archive
# ===========================================================================


class TestStageLocalArchive:
    def test_copies_and_verifies_the_file(self, tmp_path, source):
        target = tmp_path / "updates"
        result = UpdateDownloader(target_dir=target).stage_local_archive(local_info(source), source)

        assert result.path == target / "Neloaica-v2.0.0.zip"
        assert result.path.read_bytes() == PAYLOAD
        assert result.sha256 == _sha256_of(PAYLOAD)
        assert result.bytes_downloaded == len(PAYLOAD)
        assert list(target.iterdir()) == [result.path]  # no .part leftovers

    def test_the_original_file_is_only_read(self, tmp_path, source):
        UpdateDownloader(target_dir=tmp_path / "updates").stage_local_archive(
            local_info(source), source
        )
        assert source.read_bytes() == PAYLOAD

    def test_hash_mismatch_is_refused_and_leaves_nothing_behind(self, tmp_path, source):
        target = tmp_path / "updates"
        info = local_info(source, sha256="b" * 64)
        with pytest.raises(UpdateDownloadError, match="SHA-256 mismatch"):
            UpdateDownloader(target_dir=target).stage_local_archive(info, source)
        assert list(target.iterdir()) == []
        assert source.read_bytes() == PAYLOAD

    def test_without_a_published_hash_the_copy_is_still_staged(self, tmp_path, source):
        info = local_info(source, sha256=None)
        result = UpdateDownloader(target_dir=tmp_path / "updates").stage_local_archive(info, source)
        assert result.sha256 == _sha256_of(PAYLOAD)

    def test_uppercase_published_hash_matches(self, tmp_path, source):
        info = dataclasses.replace(local_info(source), sha256=_sha256_of(PAYLOAD).upper())
        result = UpdateDownloader(target_dir=tmp_path / "updates").stage_local_archive(info, source)
        assert result.path.exists()

    def test_progress_runs_from_zero_to_the_file_size(self, tmp_path, source):
        events = []
        UpdateDownloader(target_dir=tmp_path / "updates", chunk_size=100).stage_local_archive(
            local_info(source), source, on_progress=lambda done, total: events.append((done, total))
        )
        total = len(PAYLOAD)
        assert events[0] == (0, total)
        assert events[-1] == (total, total)
        assert len(events) > 3
        assert [done for done, _ in events] == sorted(done for done, _ in events)

    def test_cancel_stops_the_copy_and_cleans_up(self, tmp_path, source):
        target = tmp_path / "updates"
        calls = []

        def cancel():
            calls.append(1)
            return len(calls) >= 2  # let one chunk through

        with pytest.raises(UpdateDownloadError, match="Cancelled"):
            UpdateDownloader(target_dir=target, chunk_size=100).stage_local_archive(
                local_info(source), source, cancel=cancel
            )
        assert list(target.iterdir()) == []
        assert source.exists()

    def test_missing_source(self, tmp_path):
        target = tmp_path / "updates"
        missing = tmp_path / "nope.zip"
        with pytest.raises(UpdateDownloadError):
            UpdateDownloader(target_dir=target).stage_local_archive(local_info(missing), missing)
        assert list(target.iterdir()) == []

    def test_staging_again_replaces_the_previous_copy(self, tmp_path, source):
        downloader = UpdateDownloader(target_dir=tmp_path / "updates")
        first = downloader.stage_local_archive(local_info(source), source)
        second = downloader.stage_local_archive(local_info(source), source)
        assert first.path == second.path
        assert second.path.read_bytes() == PAYLOAD

    def test_choosing_the_already_staged_file_works(self, tmp_path, source):
        downloader = UpdateDownloader(target_dir=tmp_path / "updates")
        staged = downloader.stage_local_archive(local_info(source), source).path
        again = downloader.stage_local_archive(local_info(staged), staged)
        assert again.path.read_bytes() == PAYLOAD

    def test_accepts_a_string_source(self, tmp_path, source):
        result = UpdateDownloader(target_dir=tmp_path / "updates").stage_local_archive(
            local_info(source), str(source)
        )
        assert result.path.exists()


class TestOrchestratorStageLocalArchive:
    def test_result_is_cached_and_applied(self, tmp_path, source):
        applier = MagicMock()
        orchestrator = UpdateOrchestrator(
            Version.parse("1.0.0"), download_dir=tmp_path / "updates", applier=applier
        )
        info = local_info(source)
        result = orchestrator.stage_local_archive(info, source)

        assert orchestrator.last_download is result
        assert orchestrator.is_download_ready()
        orchestrator.apply()
        applier.apply.assert_called_once_with(result.path, info)


# ===========================================================================
# Certificate detection
# ===========================================================================


class TestCertificateDetection:
    def test_other_url_errors_are_not_certificate_errors(self, tmp_path):
        downloader = UpdateDownloader(
            target_dir=tmp_path, opener=_opener_raising(URLError("name resolution failed"))
        )
        with pytest.raises(UpdateDownloadError) as caught:
            downloader.download(_info("2.0.0"))
        assert not isinstance(caught.value, UpdateCertificateError)

    def test_certificate_error_is_still_a_download_error(self):
        assert issubclass(UpdateCertificateError, UpdateDownloadError)

    def test_a_good_download_is_unaffected(self, tmp_path):
        info = _info("2.0.0", sha256=_sha256_of(PAYLOAD))
        result = UpdateDownloader(target_dir=tmp_path, opener=_make_opener(PAYLOAD)).download(info)
        assert result.path.read_bytes() == PAYLOAD


# ===========================================================================
# Browser fallback: behaviour the original tests did not cover
# ===========================================================================


def browser_info(**changes):
    info = _info("2.0.0", sha256=_sha256_of(PAYLOAD), url="https://example.com/Neloaica-vX.zip")
    return dataclasses.replace(info, **changes) if changes else info


def run_later(delay, action):
    timer = threading.Timer(delay, action)
    timer.start()
    return timer


class TestBrowserFallbackExtra:
    def test_file_that_appears_while_waiting_is_picked_up(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        timer = run_later(0.5, lambda: (incoming / "Neloaica-vX.zip").write_bytes(PAYLOAD))
        try:
            result = UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(), incoming, timeout=10
            )
        finally:
            timer.cancel()
        assert result.path.read_bytes() == PAYLOAD

    def test_partially_written_file_is_rechecked_once_complete(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        browser_file = incoming / "Neloaica-vX.zip"
        browser_file.write_bytes(PAYLOAD[:100])  # the browser is still writing
        timer = run_later(0.7, lambda: browser_file.write_bytes(PAYLOAD))
        try:
            result = UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(), incoming, timeout=10
            )
        finally:
            timer.cancel()
        assert result.path.read_bytes() == PAYLOAD

    def test_missing_downloads_folder_times_out_cleanly(self, tmp_path):
        with pytest.raises(UpdateDownloadError, match="No matching verified ZIP"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(), tmp_path / "does-not-exist", timeout=0.3
            )

    def test_file_name_match_ignores_case(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        (incoming / "NELOAICA-VX.ZIP").write_bytes(PAYLOAD)
        result = UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
            browser_info(), incoming, timeout=2
        )
        assert result.path.read_bytes() == PAYLOAD

    def test_unrelated_zip_with_the_right_bytes_is_ignored(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        (incoming / "something-else.zip").write_bytes(PAYLOAD)
        with pytest.raises(UpdateDownloadError, match="No matching verified ZIP"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(), incoming, timeout=0.3
            )

    def test_uppercase_digest_from_a_hand_built_info_matches(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        (incoming / "Neloaica-vX.zip").write_bytes(PAYLOAD)
        info = browser_info(sha256=_sha256_of(PAYLOAD).upper())
        result = UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
            info, incoming, timeout=2
        )
        assert result.path.exists()

    @pytest.mark.parametrize(
        "url",
        [
            "http://example.com/Neloaica-vX.zip",
            "https://example.com/Neloaica-vX.exe",
            "https:///Neloaica-vX.zip",
        ],
    )
    def test_only_https_zip_urls_are_accepted(self, tmp_path, url):
        with pytest.raises(UpdateDownloadError, match="HTTPS ZIP"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(download_url=url), tmp_path, timeout=0.2
            )

    def test_malformed_digest_is_refused(self, tmp_path):
        with pytest.raises(UpdateDownloadError, match="SHA-256"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(sha256="not-a-digest"), tmp_path, timeout=0.2
            )

    def test_cancel_is_honoured_while_waiting(self, tmp_path):
        started = time.monotonic()
        with pytest.raises(UpdateDownloadError, match="cancelled"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(),
                tmp_path,
                cancel=lambda: time.monotonic() - started > 0.3,
                timeout=10,
            )

    def test_symlinks_are_never_followed(self, tmp_path):
        incoming = tmp_path / "Downloads"
        incoming.mkdir()
        real = tmp_path / "elsewhere.zip"
        real.write_bytes(PAYLOAD)
        try:
            os.symlink(real, incoming / "Neloaica-vX.zip")
        except (OSError, NotImplementedError):
            pytest.skip("symlinks are not available on this machine")
        with pytest.raises(UpdateDownloadError, match="No matching verified ZIP"):
            UpdateDownloader(target_dir=tmp_path / "staging").wait_for_browser_download(
                browser_info(), incoming, timeout=0.3
            )
