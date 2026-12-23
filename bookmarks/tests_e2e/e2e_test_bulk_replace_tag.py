from django.urls import reverse
from playwright.sync_api import expect

from bookmarks.models import Bookmark, Tag, UserProfile
from bookmarks.tests_e2e.helpers import LinkdingE2ETestCase


class BulkReplaceTagE2ETestCase(LinkdingE2ETestCase):
    def locate_replace_modal(self):
        modal = self.page.locator("ld-bulk-replace-modal")
        expect(modal).to_be_visible()
        return modal

    def test_bulk_replace_selected_bookmarks_with_new_and_existing_tag_and_persists(
        self,
    ):
        old_tag = self.setup_tag(name="python-2")
        existing_new_tag = self.setup_tag(name="python-3")
        keep_tag = self.setup_tag(name="backend")

        bm_replace_new = self.setup_bookmark(title="Alpha", tags=[old_tag, keep_tag])
        bm_replace_existing = self.setup_bookmark(
            title="Beta", tags=[old_tag, existing_new_tag]
        )
        bm_without_old = self.setup_bookmark(title="Gamma", tags=[keep_tag])
        bm_unselected = self.setup_bookmark(title="Delta", tags=[old_tag])

        self.open(reverse("linkding:bookmarks.index"))
        self.locate_bulk_edit_toggle().click()

        self.locate_bookmark("Alpha").locator("label.bulk-edit-checkbox").click()
        self.locate_bookmark("Beta").locator("label.bulk-edit-checkbox").click()
        self.locate_bookmark("Gamma").locator("label.bulk-edit-checkbox").click()

        self.select_bulk_action("bulk_replace")
        self.locate_bulk_edit_bar().locator("button[name='bulk_execute']").click()

        confirm = self.locate_confirm_dialog()
        expect(confirm).to_contain_text("Replace tag on selected bookmarks?")
        confirm.get_by_role("button", name="Confirm").click()

        modal = self.locate_replace_modal()
        modal.get_by_label("Existing tag").fill("python-2")
        modal.get_by_label("Replacement tag").fill("rust")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        toast = self.page.locator("#bulk-replace-toast")
        expect(toast).to_be_visible()
        expect(toast).to_contain_text(
            'Replaced tag "python-2" with "rust" on 2 bookmarks.'
        )

        # Reload page to verify persistence
        self.page.reload()
        bm_replace_new.refresh_from_db()
        bm_replace_existing.refresh_from_db()
        bm_without_old.refresh_from_db()
        bm_unselected.refresh_from_db()

        rust_tag = Tag.objects.get(owner=self.get_or_create_test_user(), name="rust")
        self.assertCountEqual(bm_replace_new.tags.all(), [rust_tag, keep_tag])
        self.assertCountEqual(
            bm_replace_existing.tags.all(), [rust_tag, existing_new_tag]
        )
        self.assertEqual(
            Bookmark.tags.through.objects.filter(
                bookmark_id=bm_replace_existing.id, tag=existing_new_tag
            ).count(),
            1,
        )
        self.assertCountEqual(bm_without_old.tags.all(), [keep_tag])
        self.assertCountEqual(bm_unselected.tags.all(), [old_tag])

    def test_remove_bookmark_while_replace_tag_is_selected(self):
        selected = self.setup_bookmark(title="Selected bookmark")
        other = self.setup_bookmark(title="Other bookmark")

        self.open(reverse("linkding:bookmarks.index"))
        self.locate_bulk_edit_toggle().click()
        self.locate_bookmark(selected.title).locator("label.bulk-edit-checkbox").click()
        self.select_bulk_action("bulk_replace")
        self.locate_bookmark(other.title).get_by_role("button", name="Remove").click()

        confirm = self.locate_confirm_dialog()
        expect(confirm).to_contain_text("Are you sure?")
        confirm.get_by_role("button", name="Confirm").click()

        expect(self.locate_bookmark(other.title)).to_have_count(0)
        self.assertFalse(Bookmark.objects.filter(pk=other.pk).exists())
        self.assertTrue(Bookmark.objects.filter(pk=selected.pk).exists())

    def test_bulk_replace_keyboard_navigation_and_narrow_dark_mode(self):
        user = self.get_or_create_test_user()
        profile = UserProfile.objects.get(user=user)
        profile.theme = UserProfile.THEME_DARK
        profile.save()

        old_tag = self.setup_tag(name="dark-old")
        self.setup_bookmark(title="Dark Bookmark", tags=[old_tag])

        self.page = None
        self._ensure_playwright()
        context = self.browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies(
            [
                {
                    "name": "ld_sessionid",
                    "value": self.cookie.value,
                    "domain": self.live_server_url.replace("http:", ""),
                    "path": "/",
                }
            ]
        )
        self.context = context
        self.page = context.new_page()
        self.page.goto(self.live_server_url + reverse("linkding:bookmarks.index"))

        # On narrow viewports (<=600px), Filters opens the filter drawer; desktop toggle is visible >600px.
        # Resize to 700px to test keyboard bulk-edit toggle, then resize to 390px to verify narrow modal layout.
        self.page.set_viewport_size({"width": 700, "height": 844})
        toggle = self.locate_bulk_edit_toggle()
        toggle.focus()
        self.page.keyboard.press("Enter")
        expect(self.locate_bulk_edit_bar()).to_be_visible()

        self.page.set_viewport_size({"width": 390, "height": 844})
        self.locate_bookmark("Dark Bookmark").locator(
            "label.bulk-edit-checkbox"
        ).click()

        # Select Replace tag and open modal via keyboard on narrow screen
        select = self.locate_bulk_edit_bar().locator('select[name="bulk_action"]')
        select.focus()
        select.select_option("bulk_replace")

        execute_btn = self.locate_bulk_edit_bar().locator("button[name='bulk_execute']")
        execute_btn.focus()
        self.page.keyboard.press("Enter")

        confirm = self.locate_confirm_dialog()
        confirm_btn = confirm.get_by_role("button", name="Confirm")
        expect(confirm_btn).to_be_visible()
        confirm_btn.focus()
        self.page.keyboard.press("Enter")

        modal = self.locate_replace_modal()
        dialog = modal.locator(".modal-container")
        expect(dialog).to_have_attribute("aria-modal", "true")
        box = dialog.bounding_box()
        self.assertIsNotNone(box)
        self.assertLessEqual(box["width"], 390)
        self.assertGreaterEqual(box["x"], 0)

        # Verify dark mode contrast and focus on Existing tag input
        expect(modal.get_by_label("Existing tag")).to_be_focused()
        colors = self.page.evaluate(
            """() => {
                const container = document.querySelector('ld-bulk-replace-modal .modal-container');
                const style = getComputedStyle(container);
                return { color: style.color, bg: style.backgroundColor };
            }"""
        )
        self.assertNotEqual(colors["color"], colors["bg"])

        # Press Escape to close modal and return focus to Execute button
        self.page.keyboard.press("Escape")
        expect(modal).not_to_be_visible()
        self.assertIsNone(dialog.get_attribute("aria-modal"))
        expect(execute_btn).to_be_focused()

    def test_bulk_replace_validation_feedback_and_select_across_scope(self):
        self.setup_numbered_bookmarks(25, prefix="Match")
        self.setup_numbered_bookmarks(5, prefix="Other")
        old_tag = self.setup_tag(name="scope-old")
        for bm in Bookmark.objects.all():
            bm.tags.add(old_tag)

        self.open(reverse("linkding:bookmarks.index") + "?q=Match")
        self.locate_bulk_edit_toggle().click()
        self.locate_bulk_edit_select_all().click()
        self.locate_bulk_edit_select_across().click()

        self.select_bulk_action("bulk_replace")
        self.locate_bulk_edit_bar().locator("button[name='bulk_execute']").click()
        self.locate_confirm_dialog().get_by_role("button", name="Confirm").click()

        modal = self.locate_replace_modal()
        # Submit equivalent tag names to verify validation feedback
        modal.get_by_label("Existing tag").fill("scope-old")
        modal.get_by_label("Replacement tag").fill("SCOPE-OLD")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        toast = self.page.locator("#bulk-replace-toast")
        expect(toast).to_be_visible()
        expect(toast).to_contain_text(
            "Replacement tag must be different from the existing tag."
        )
        expect(modal).to_be_visible()

        # Now submit valid replacement across search query (?q=Match)
        modal.get_by_label("Replacement tag").fill("scope-new")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        expect(toast).to_contain_text(
            'Replaced tag "scope-old" with "scope-new" on 25 bookmarks.'
        )
        self.assertEqual(Bookmark.objects.filter(tags__name="scope-new").count(), 25)
        self.assertEqual(
            Bookmark.objects.filter(
                title__startswith="Other", tags__name="scope-old"
            ).count(),
            5,
        )

    def test_bulk_replace_zero_matches_and_archived_page(self):
        old_tag = self.setup_tag(name="unused-old")
        archived_bm = self.setup_bookmark(
            title="Archived Item", tags=[old_tag], is_archived=True
        )
        active_bm = self.setup_bookmark(title="Active Item")

        # 1. Active page zero-match replacement must not create target tag
        self.open(reverse("linkding:bookmarks.index"))
        self.locate_bulk_edit_toggle().click()
        self.locate_bookmark("Active Item").locator("label.bulk-edit-checkbox").click()
        self.select_bulk_action("bulk_replace")
        self.locate_bulk_edit_bar().locator("button[name='bulk_execute']").click()
        self.locate_confirm_dialog().get_by_role("button", name="Confirm").click()

        modal = self.locate_replace_modal()
        modal.get_by_label("Existing tag").fill("unused-old")
        modal.get_by_label("Replacement tag").fill("should-not-exist")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        toast = self.page.locator("#bulk-replace-toast")
        expect(toast).to_be_visible()
        expect(toast).to_contain_text("No matching bookmarks")
        self.assertFalse(Tag.objects.filter(name="should-not-exist").exists())

        # 2. Non-existent source tag shows validation error and keeps modal open
        modal.get_by_label("Existing tag").fill("ghost-tag")
        modal.get_by_label("Replacement tag").fill("valid-target")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        expect(toast).to_contain_text('Tag "ghost-tag" does not exist.')
        expect(modal).to_be_visible()
        self.assertFalse(Tag.objects.filter(name="valid-target").exists())

        # 3. Replace tag on archived bookmarks page persists cleanly
        self.open(reverse("linkding:bookmarks.archived"))
        self.locate_bulk_edit_toggle().click()
        self.locate_bookmark("Archived Item").locator(
            "label.bulk-edit-checkbox"
        ).click()
        self.select_bulk_action("bulk_replace")
        self.locate_bulk_edit_bar().locator("button[name='bulk_execute']").click()
        self.locate_confirm_dialog().get_by_role("button", name="Confirm").click()

        modal = self.locate_replace_modal()
        modal.get_by_label("Existing tag").fill("unused-old")
        modal.get_by_label("Replacement tag").fill("archived-new")
        modal.get_by_role("button", name="Replace tag", exact=True).click()

        toast = self.page.locator("#bulk-replace-toast")
        expect(toast).to_contain_text(
            'Replaced tag "unused-old" with "archived-new" on 1 bookmark.'
        )
        archived_bm.refresh_from_db()
        active_bm.refresh_from_db()
        self.assertCountEqual(
            list(archived_bm.tags.values_list("name", flat=True)), ["archived-new"]
        )
        self.assertCountEqual(active_bm.tags.all(), [])
