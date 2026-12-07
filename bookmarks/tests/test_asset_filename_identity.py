"""Distinct asset contents must not share a generated file."""

import gzip
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase
from django.utils import timezone

from bookmarks.models import Bookmark, BookmarkAsset
from bookmarks.services import assets


class AssetFilenameIdentityTests(TransactionTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        override = self.settings(LD_ASSET_FOLDER=str(self.folder))
        override.enable()
        self.addCleanup(override.disable)
        user = User.objects.create_user(username="fixture")
        self.date = timezone.now().replace(microsecond=0)
        self.bookmark = Bookmark.objects.create(
            owner=user,
            url="https://example.com/same",
            date_added=self.date,
            date_modified=self.date,
        )

    def read(self, asset):
        with assets.open_asset_file(asset) as stream:
            return stream.read()

    def create_html(self, payload):
        asset = assets.create_snapshot_asset(self.bookmark)
        asset.date_created = self.date
        asset.save()
        with mock.patch.object(
            assets.singlefile,
            "create_snapshot",
            side_effect=lambda url, path: Path(path).write_bytes(payload),
        ):
            assets._create_html_snapshot(asset)
        return asset

    def test_same_second_html_preserves_both_payloads_and_deletion(self):
        first = self.create_html(b"first")
        second = self.create_html(b"second")
        self.assertNotEqual(first.file, second.file)
        self.assertEqual(self.read(first), b"first")
        self.assertEqual(self.read(second), b"second")
        assets.remove_asset(first)
        self.assertEqual(self.read(second), b"second")

    def test_snapshot_uploads_without_primary_keys_preserve_both_payloads(self):
        with mock.patch.object(assets.timezone, "now", return_value=self.date):
            first = assets.upload_snapshot(self.bookmark, b"first")
            second = assets.upload_snapshot(self.bookmark, b"second")
        self.assertNotEqual(first.file, second.file)
        self.assertEqual(self.read(first), b"first")
        self.assertEqual(self.read(second), b"second")

    def test_named_uploads_without_primary_keys_preserve_both_payloads(self):
        with mock.patch.object(assets.timezone, "now", return_value=self.date):
            first = assets.upload_asset(
                self.bookmark, SimpleUploadedFile("same.txt", b"first")
            )
            second = assets.upload_asset(
                self.bookmark, SimpleUploadedFile("same.txt", b"second")
            )
        self.assertNotEqual(first.file, second.file)
        self.assertEqual(self.read(first), b"first")
        self.assertEqual(self.read(second), b"second")

    def test_saved_asset_retry_reuses_filename(self):
        asset = self.create_html(b"first")
        filename = asset.file
        asset = BookmarkAsset.objects.select_related("bookmark").get(pk=asset.pk)
        with mock.patch.object(
            assets.singlefile,
            "create_snapshot",
            side_effect=lambda url, path: Path(path).write_bytes(b"retry"),
        ):
            assets._create_html_snapshot(asset)
        self.assertEqual(asset.file, filename)
        self.assertEqual(len(list(self.folder.glob("*.gz"))), 1)
        self.assertEqual(self.read(asset), b"retry")

    def test_legacy_filename_can_still_be_read_streamed_and_removed(self):
        asset = assets.create_snapshot_asset(self.bookmark)
        asset.file = "snapshot_2023-08-11_214511_https___example.com.html.gz"
        asset.gzip = True
        asset.status = BookmarkAsset.STATUS_COMPLETE
        with gzip.open(self.folder / asset.file, "wb") as stream:
            stream.write(b"legacy")
        asset.save()
        self.assertEqual(self.read(asset), b"legacy")
        response = assets.stream_asset_file(asset)
        self.assertEqual(b"".join(response.streaming_content), b"legacy")
        response.close()
        path = self.folder / asset.file
        assets.remove_asset(asset)
        self.assertFalse(path.exists())
