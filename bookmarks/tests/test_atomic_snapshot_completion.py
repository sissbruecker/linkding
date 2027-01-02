"""Regression for a single snapshot writer's final database updates."""

import gzip
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from bookmarks.models import Bookmark, BookmarkAsset
from bookmarks.services import assets, tasks


class InterruptedWrite(BaseException):
    pass


class AtomicSnapshotCompletionTests(TransactionTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        override = self.settings(LD_ASSET_FOLDER=str(self.folder))
        override.enable()
        self.addCleanup(override.disable)
        user = User.objects.create_user(username="fixture")
        self.bookmark = Bookmark.objects.create(
            owner=user,
            url="https://example.com/snapshot",
            date_added=timezone.now(),
            date_modified=timezone.now(),
        )
        self.asset = assets.create_snapshot_asset(self.bookmark)
        self.asset.save()

        def writer(url, path):
            self.assertFalse(connection.in_atomic_block)
            Path(path).write_text("<html>fixture</html>", encoding="utf-8")

        patcher = mock.patch.object(
            assets.singlefile, "create_snapshot", side_effect=writer
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.content_type = self.enterContext(
            mock.patch.object(assets, "detect_content_type", return_value="text/html")
        )

    def check_interruption(self, previous, extension="html"):
        with (
            mock.patch.object(Bookmark, "save", side_effect=InterruptedWrite),
            self.assertRaises(InterruptedWrite),
        ):
            assets.create_snapshot(self.asset)
        self.asset.refresh_from_db()
        self.bookmark.refresh_from_db()
        self.assertEqual(self.asset.status, BookmarkAsset.STATUS_PENDING)
        self.assertEqual(self.bookmark.latest_snapshot_id, previous)
        self.assertEqual(tasks._get_next_pending_asset().id, self.asset.id)
        self.assertEqual(len(list(self.folder.glob(f"*.{extension}.gz"))), 1)

    def test_interrupted_first_snapshot_stays_pending(self):
        self.check_interruption(None)

    def create_previous_snapshot(self):
        previous = assets.create_snapshot_asset(self.bookmark)
        previous.status = BookmarkAsset.STATUS_COMPLETE
        previous.save()
        self.bookmark.latest_snapshot = previous
        self.bookmark.save()
        return previous.id

    def test_interrupted_replacement_preserves_previous_pointer(self):
        self.check_interruption(self.create_previous_snapshot())

    def check_pdf_retry(self, previous):
        payload = b"%PDF-1.4\nfixture\n%%EOF"
        self.content_type.return_value = "application/pdf"

        def chunks(chunk_size):
            self.assertFalse(connection.in_atomic_block)
            yield payload

        with mock.patch.object(assets.http_client, "get") as get:
            response = get.return_value.__enter__.return_value
            response.headers = {}
            response.iter_content.side_effect = chunks
            self.check_interruption(previous, "pdf")
            assets.create_snapshot(self.asset)

        self.asset.refresh_from_db()
        self.bookmark.refresh_from_db()
        self.assertEqual(self.asset.status, BookmarkAsset.STATUS_COMPLETE)
        self.assertEqual(self.asset.content_type, BookmarkAsset.CONTENT_TYPE_PDF)
        self.assertEqual(self.bookmark.latest_snapshot_id, self.asset.id)
        with gzip.open(self.folder / self.asset.file, "rb") as snapshot:
            self.assertEqual(snapshot.read(), payload)

    def test_interrupted_first_pdf_can_be_retried(self):
        self.check_pdf_retry(None)

    def test_interrupted_pdf_replacement_preserves_previous_pointer(self):
        self.check_pdf_retry(self.create_previous_snapshot())

    def test_normal_completion_updates_both_rows(self):
        assets.create_snapshot(self.asset)
        self.asset.refresh_from_db()
        self.bookmark.refresh_from_db()
        self.assertEqual(self.asset.status, BookmarkAsset.STATUS_COMPLETE)
        self.assertEqual(self.bookmark.latest_snapshot_id, self.asset.id)
        self.assertTrue((self.folder / self.asset.file).is_file())
