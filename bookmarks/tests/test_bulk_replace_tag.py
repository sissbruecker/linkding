from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from bookmarks.forms import BookmarkBulkReplaceTagForm
from bookmarks.models import Bookmark, Tag
from bookmarks.services.bookmarks import replace_tag_bookmarks
from bookmarks.tests.helpers import BookmarkFactoryMixin


class BulkReplaceTagServiceTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self) -> None:
        self.user = self.get_or_create_test_user()

    def test_replace_tag_with_new_tag(self):
        old_tag = self.setup_tag(name="python-3")
        other_tag = self.setup_tag(name="backend")
        bookmark = self.setup_bookmark(tags=[old_tag, other_tag])

        success, count = replace_tag_bookmarks(
            [bookmark.id], "python-3", "python-3.15", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 1)
        bookmark.refresh_from_db()
        self.assertCountEqual(
            bookmark.tags.all(), [other_tag, Tag.objects.get(name="python-3.15")]
        )
        self.assertEqual(
            list(bookmark.tags.values_list("name", flat=True)),
            ["backend", "python-3.15"],
        )

    def test_replace_tag_with_existing_tag_and_reuses_target(self):
        old_tag = self.setup_tag(name="js")
        existing_new_tag = self.setup_tag(name="javascript")
        bookmark = self.setup_bookmark(tags=[old_tag])

        initial_tag_count = Tag.objects.count()
        success, count = replace_tag_bookmarks(
            [bookmark.id], "js", "javascript", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 1)
        self.assertEqual(Tag.objects.count(), initial_tag_count)
        bookmark.refresh_from_db()
        self.assertCountEqual(bookmark.tags.all(), [existing_new_tag])

    def test_replace_tag_when_bookmark_already_has_both_tags_keeps_single_target_relation(
        self,
    ):
        old_tag = self.setup_tag(name="py")
        new_tag = self.setup_tag(name="python")
        other_tag = self.setup_tag(name="coding")
        bookmark = self.setup_bookmark(tags=[old_tag, new_tag, other_tag])

        BookmarkToTagRelationship = Bookmark.tags.through
        self.assertEqual(
            3, BookmarkToTagRelationship.objects.filter(bookmark_id=bookmark.id).count()
        )

        success, count = replace_tag_bookmarks([bookmark.id], "py", "python", self.user)

        self.assertTrue(success)
        self.assertEqual(count, 1)
        bookmark.refresh_from_db()
        self.assertCountEqual(bookmark.tags.all(), [new_tag, other_tag])
        self.assertEqual(
            2, BookmarkToTagRelationship.objects.filter(bookmark_id=bookmark.id).count()
        )

    def test_replace_tag_case_insensitive_matching_and_sanitization(self):
        old_tag = self.setup_tag(name="machine-learning")
        bookmark = self.setup_bookmark(tags=[old_tag])

        success, count = replace_tag_bookmarks(
            [bookmark.id], "  MACHINE-LEARNING  ", "ML", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 1)
        bookmark.refresh_from_db()
        self.assertCountEqual(
            list(bookmark.tags.values_list("name", flat=True)), ["ML"]
        )

    def test_replace_tag_only_affects_selected_bookmarks(self):
        old_tag = self.setup_tag(name="old")
        new_tag = self.setup_tag(name="new")
        bookmark1 = self.setup_bookmark(tags=[old_tag])
        bookmark2 = self.setup_bookmark(tags=[old_tag])

        success, count = replace_tag_bookmarks([bookmark1.id], "old", "new", self.user)

        self.assertTrue(success)
        self.assertEqual(count, 1)
        bookmark1.refresh_from_db()
        bookmark2.refresh_from_db()
        self.assertCountEqual(bookmark1.tags.all(), [new_tag])
        self.assertCountEqual(bookmark2.tags.all(), [old_tag])

    def test_replace_tag_ignores_selected_bookmarks_without_old_tag(self):
        old_tag = self.setup_tag(name="old")
        new_tag = self.setup_tag(name="new")
        untouched_tag = self.setup_tag(name="stay")
        bookmark_with_old = self.setup_bookmark(tags=[old_tag])
        bookmark_without_old = self.setup_bookmark(tags=[untouched_tag])

        success, count = replace_tag_bookmarks(
            [bookmark_with_old.id, bookmark_without_old.id], "old", "new", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 1)
        bookmark_with_old.refresh_from_db()
        bookmark_without_old.refresh_from_db()
        self.assertCountEqual(bookmark_with_old.tags.all(), [new_tag])
        self.assertCountEqual(bookmark_without_old.tags.all(), [untouched_tag])

    def test_replace_tag_only_affects_user_owned_bookmarks(self):
        other_user = self.setup_user()
        old_tag = self.setup_tag(name="shared-name")
        new_tag = self.setup_tag(name="target")
        other_old_tag = self.setup_tag(name="shared-name", user=other_user)

        own_bookmark = self.setup_bookmark(tags=[old_tag])
        other_bookmark = self.setup_bookmark(tags=[other_old_tag], user=other_user)

        success, count = replace_tag_bookmarks(
            [own_bookmark.id, other_bookmark.id], "shared-name", "target", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 1)
        own_bookmark.refresh_from_db()
        other_bookmark.refresh_from_db()
        self.assertCountEqual(own_bookmark.tags.all(), [new_tag])
        self.assertCountEqual(other_bookmark.tags.all(), [other_old_tag])
        self.assertFalse(Tag.objects.filter(name="target", owner=other_user).exists())

    def test_replace_tag_does_not_globally_rename_tag(self):
        old_tag = self.setup_tag(name="legacy")
        new_tag = self.setup_tag(name="modern")
        selected_bm = self.setup_bookmark(tags=[old_tag])
        unselected_bm = self.setup_bookmark(tags=[old_tag])

        replace_tag_bookmarks([selected_bm.id], "legacy", "modern", self.user)

        selected_bm.refresh_from_db()
        unselected_bm.refresh_from_db()
        self.assertCountEqual(selected_bm.tags.all(), [new_tag])
        self.assertCountEqual(unselected_bm.tags.all(), [old_tag])
        self.assertTrue(Tag.objects.filter(name="legacy", owner=self.user).exists())

    def test_replace_tag_valid_zero_matches_creates_no_new_tag(self):
        old_tag = self.setup_tag(name="unused")
        bookmark = self.setup_bookmark()

        success, count = replace_tag_bookmarks(
            [bookmark.id], "unused", "brand-new-tag", self.user
        )

        self.assertTrue(success)
        self.assertEqual(count, 0)
        self.assertFalse(Tag.objects.filter(name="brand-new-tag").exists())
        self.assertTrue(Tag.objects.filter(id=old_tag.id).exists())

    def test_replace_tag_rejects_empty_equivalent_multi_and_overlong_inputs(self):
        self.setup_tag(name="python")
        self.setup_tag(name="django")
        bookmark = self.setup_bookmark(tags=[Tag.objects.get(name="python")])

        invalid_pairs = [
            ("", "django"),
            ("   ", "django"),
            ("python", ""),
            ("python", "   "),
            ("python", "python"),
            ("python", "  PYTHON  "),
            ("python django", "python3"),
            ("python,django", "python3"),
            ("python", "django web"),
            ("python", "django,web"),
            ("a" * 65, "django"),
            ("python", "b" * 65),
        ]

        for old_name, new_name in invalid_pairs:
            with self.subTest(old_name=old_name, new_name=new_name):
                success, count = replace_tag_bookmarks(
                    [bookmark.id], old_name, new_name, self.user
                )
                self.assertFalse(success)
                self.assertEqual(count, 0)

        bookmark.refresh_from_db()
        self.assertCountEqual(
            list(bookmark.tags.values_list("name", flat=True)), ["python"]
        )
        self.assertFalse(Tag.objects.filter(name__startswith="b" * 65).exists())

    def test_replace_tag_rejects_nonexistent_source_tag(self):
        bookmark = self.setup_bookmark()

        success, count = replace_tag_bookmarks(
            [bookmark.id], "missing-tag", "new-tag", self.user
        )

        self.assertFalse(success)
        self.assertEqual(count, 0)
        self.assertFalse(Tag.objects.filter(name="new-tag").exists())
        self.assertFalse(Tag.objects.filter(name="missing-tag").exists())

    def test_replace_tag_is_atomic_on_database_failure(self):
        old_tag = self.setup_tag(name="before")
        bookmark1 = self.setup_bookmark(tags=[old_tag])
        bookmark2 = self.setup_bookmark(tags=[old_tag])

        BookmarkToTagRelationship = Bookmark.tags.through

        def failing_delete_filter(*args, **kwargs):
            # Fail mid-transaction right after new tag and new relationships were written
            raise DatabaseError("Simulated write failure")

        with (
            patch.object(
                BookmarkToTagRelationship.objects,
                "filter",
                side_effect=failing_delete_filter,
            ),
            self.assertRaises(DatabaseError),
        ):
            replace_tag_bookmarks(
                [bookmark1.id, bookmark2.id], "before", "after", self.user
            )

        self.assertFalse(Tag.objects.filter(name="after").exists())
        bookmark1.refresh_from_db()
        bookmark2.refresh_from_db()
        self.assertCountEqual(bookmark1.tags.all(), [old_tag])
        self.assertCountEqual(bookmark2.tags.all(), [old_tag])


class BookmarkBulkReplaceTagFormTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self) -> None:
        self.user = self.get_or_create_test_user()

    def test_form_valid_inputs(self):
        self.setup_tag(name="old-tag")
        form = BookmarkBulkReplaceTagForm(
            self.user,
            {"bulk_old_tag_name": "OLD-TAG", "bulk_new_tag_name": "new-tag"},
        )
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["bulk_old_tag_name"], "OLD-TAG")
        self.assertEqual(form.cleaned_data["bulk_new_tag_name"], "new-tag")

    def test_form_validation_errors(self):
        self.setup_tag(name="existing")
        invalid_cases = [
            (
                {"bulk_old_tag_name": "", "bulk_new_tag_name": "new"},
                "bulk_old_tag_name",
            ),
            (
                {"bulk_old_tag_name": "existing", "bulk_new_tag_name": ""},
                "bulk_new_tag_name",
            ),
            (
                {"bulk_old_tag_name": "existing", "bulk_new_tag_name": "EXISTING"},
                "bulk_new_tag_name",
            ),
            (
                {"bulk_old_tag_name": "nonexistent", "bulk_new_tag_name": "new"},
                "bulk_old_tag_name",
            ),
            (
                {"bulk_old_tag_name": "existing", "bulk_new_tag_name": "two tags"},
                "bulk_new_tag_name",
            ),
            (
                {"bulk_old_tag_name": "existing", "bulk_new_tag_name": "two,tags"},
                "bulk_new_tag_name",
            ),
            (
                {"bulk_old_tag_name": "existing", "bulk_new_tag_name": "x" * 65},
                "bulk_new_tag_name",
            ),
        ]
        for payload, expected_field in invalid_cases:
            with self.subTest(payload=payload):
                form = BookmarkBulkReplaceTagForm(self.user, payload)
                self.assertFalse(form.is_valid())
                self.assertIn(expected_field, form.errors)


class BookmarkBulkReplaceTagViewTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self) -> None:
        self.user = self.get_or_create_test_user()
        self.client.force_login(self.user)

    def test_bulk_replace_view_persists_and_returns_turbo_update(self):
        old_tag = self.setup_tag(name="v1")
        new_tag = self.setup_tag(name="v2")
        bm1 = self.setup_bookmark(tags=[old_tag])
        bm2 = self.setup_bookmark(tags=[old_tag])

        response = self.client.post(
            reverse("linkding:bookmarks.index.action"),
            {
                "bulk_action": "bulk_replace",
                "bulk_execute": "",
                "bulk_old_tag_name": "v1",
                "bulk_new_tag_name": "v2",
                "bookmark_id": [str(bm1.id), str(bm2.id)],
            },
            headers={"Accept": "text/vnd.turbo-stream.html"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            '<div class="toast toast-success" role="alert">Replaced tag &quot;v1&quot; with &quot;v2&quot; on 2 bookmarks.</div>',
            response.content.decode(),
        )
        bm1.refresh_from_db()
        bm2.refresh_from_db()
        self.assertCountEqual(bm1.tags.all(), [new_tag])
        self.assertCountEqual(bm2.tags.all(), [new_tag])

        # Reload page and confirm persisted state
        get_response = self.client.get(reverse("linkding:bookmarks.index"))
        self.assertEqual(get_response.status_code, 200)
        self.assertContains(get_response, "?q=%23v2")

    def test_bulk_replace_view_preserves_unrelated_selected_and_unselected_bookmarks(
        self,
    ):
        old_tag = self.setup_tag(name="old")
        new_tag = self.setup_tag(name="new")
        keep_tag = self.setup_tag(name="keep")
        bm_with_old = self.setup_bookmark(tags=[old_tag, keep_tag])
        bm_without_old = self.setup_bookmark(tags=[keep_tag])
        bm_unselected = self.setup_bookmark(tags=[old_tag])

        response = self.client.post(
            reverse("linkding:bookmarks.index.action"),
            {
                "bulk_action": "bulk_replace",
                "bulk_execute": "",
                "bulk_old_tag_name": "old",
                "bulk_new_tag_name": "new",
                "bookmark_id": [str(bm_with_old.id), str(bm_without_old.id)],
            },
            headers={"Accept": "text/vnd.turbo-stream.html"},
        )

        self.assertEqual(response.status_code, 200)
        bm_with_old.refresh_from_db()
        bm_without_old.refresh_from_db()
        bm_unselected.refresh_from_db()
        self.assertCountEqual(bm_with_old.tags.all(), [new_tag, keep_tag])
        self.assertCountEqual(bm_without_old.tags.all(), [keep_tag])
        self.assertCountEqual(bm_unselected.tags.all(), [old_tag])

    def test_bulk_replace_view_zero_matches_feedback_and_no_tag_created(self):
        old_tag = self.setup_tag(name="v1")
        bm = self.setup_bookmark()

        response = self.client.post(
            reverse("linkding:bookmarks.index.action"),
            {
                "bulk_action": "bulk_replace",
                "bulk_execute": "",
                "bulk_old_tag_name": "v1",
                "bulk_new_tag_name": "unused-target",
                "bookmark_id": [str(bm.id)],
            },
            headers={"Accept": "text/vnd.turbo-stream.html"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("No matching bookmarks", response.content.decode())
        self.assertFalse(Tag.objects.filter(name="unused-target").exists())
        self.assertTrue(Tag.objects.filter(id=old_tag.id).exists())

    def test_bulk_replace_view_invalid_input_returns_422_with_error_feedback(self):
        old_tag = self.setup_tag(name="v1")
        bm = self.setup_bookmark(tags=[old_tag])

        response = self.client.post(
            reverse("linkding:bookmarks.index.action"),
            {
                "bulk_action": "bulk_replace",
                "bulk_execute": "",
                "bulk_old_tag_name": "v1",
                "bulk_new_tag_name": "V1",
                "bookmark_id": [str(bm.id)],
            },
            headers={"Accept": "text/vnd.turbo-stream.html"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Replacement tag must be different from the existing tag.",
            response.content.decode(),
        )
        self.assertIn("toast-error", response.content.decode())
        bm.refresh_from_db()
        self.assertCountEqual(bm.tags.all(), [old_tag])

    def test_bulk_replace_view_database_failure_rolls_back_atomically(self):
        old_tag = self.setup_tag(name="v1")
        bm1 = self.setup_bookmark(tags=[old_tag])
        bm2 = self.setup_bookmark(tags=[old_tag])

        with patch(
            "bookmarks.views.bookmarks.replace_tag_bookmarks",
            side_effect=DatabaseError("Simulated DB write error"),
        ):
            response = self.client.post(
                reverse("linkding:bookmarks.index.action"),
                {
                    "bulk_action": "bulk_replace",
                    "bulk_execute": "",
                    "bulk_old_tag_name": "v1",
                    "bulk_new_tag_name": "v2",
                    "bookmark_id": [str(bm1.id), str(bm2.id)],
                },
                headers={"Accept": "text/vnd.turbo-stream.html"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("toast-error", response.content.decode())
        self.assertIn("database error", response.content.decode())
        bm1.refresh_from_db()
        bm2.refresh_from_db()
        self.assertCountEqual(bm1.tags.all(), [old_tag])
        self.assertCountEqual(bm2.tags.all(), [old_tag])
