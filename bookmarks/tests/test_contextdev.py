import json
from unittest.mock import MagicMock, patch

import requests
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from bookmarks.models import Bookmark
from bookmarks.tests.helpers import BookmarkFactoryMixin

URL = "https://example.com/article"
API_KEY = "test-only-key"


@override_settings(LD_CONTEXT_DEV_API_KEY=API_KEY)
class ContextMetadataTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self):
        self.admin = self.setup_superuser()
        self.client.force_login(self.admin)
        self.endpoint = reverse("linkding:bookmarks.context_metadata")
        self.new = reverse("linkding:bookmarks.new")
        self.request = self.enterContext(
            patch("bookmarks.services.http_client.request")
        )
        self.dns = self.enterContext(patch("socket.getaddrinfo"))
        self.dns.return_value = [(2, 1, 6, "", ("93.184.216.34", 443))]
        self.response = MagicMock(status_code=200, headers={})
        self.request.return_value.__enter__.return_value = self.response

    def lookup(self, url=URL):
        return self.client.post(self.endpoint, {"url": url, "notes": "Private"})

    def test_explicit_post_returns_only_metadata_without_saving(self):
        page = self.client.get(self.new)
        self.assertContains(page, "Context.dev")
        self.assertNotContains(page, API_KEY)
        self.assertEqual(self.client.get(self.endpoint).status_code, 405)
        self.request.assert_not_called()
        self.response.iter_content.return_value = [
            b'{"metadata":{"title":"  Hello',
            b'   world ", "description":"Article", "extra":"ignored"}}',
        ]
        response = self.lookup()
        self.assertEqual(
            response.json(), {"title": "Hello world", "description": "Article"}
        )
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(Bookmark.objects.exists())
        self.request.assert_called_once()
        args, kwargs = self.request.call_args
        self.assertEqual(args, ("POST", "https://api.context.dev/v1/web/scrape"))
        self.assertEqual(kwargs["json"], {"url": URL, "maxAgeMs": 0})
        self.assertEqual(kwargs["headers"]["Authorization"], f"Bearer {API_KEY}")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["stream"])

    def test_requires_csrf_admin_and_configured_key(self):
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(self.endpoint, {"url": URL}).status_code, 403)
        for key in ("", "invalid key", "invalid\nkey"):
            with self.settings(LD_CONTEXT_DEV_API_KEY=key):
                self.assertNotContains(self.client.get(self.new), "Context.dev")
                self.assertEqual(self.lookup().status_code, 403)
        self.client.force_login(self.get_or_create_test_user())
        self.assertNotContains(self.client.get(self.new), "Context.dev")
        self.assertEqual(self.lookup().status_code, 403)
        self.client.logout()
        self.assertEqual(self.lookup().status_code, 302)
        self.request.assert_not_called()
        self.dns.assert_not_called()

    def test_rejects_existing_private_and_sensitive_urls(self):
        self.setup_bookmark(user=self.admin, url=URL)
        for url in (
            URL,
            "http://example.com",
            "https://localhost",
            "https://10.1",
            "https://127.1",
            "https://2130706433",
            "https://[::1]",
            "https://user:pass@example.com",
            "https://example.com/?signature=foo",
            "https://example.com/#secret",
            "https://example.com:8080/",
            "https://example.internal/",
            "https://example.com/a\\b",
            "https://example.com/\n",
            "https://intranet.local/",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.lookup(url).status_code, 400)
        self.dns.assert_not_called()
        self.dns.return_value.append((2, 1, 6, "", ("10.0.0.1", 443)))
        with self.settings(LD_ALLOWED_INTERNAL_HOSTS="*"):
            self.assertEqual(
                self.lookup("https://private.example.com").status_code, 400
            )
        self.request.assert_not_called()

    def test_provider_failures_do_not_leak_secrets_or_retry(self):
        for status in (301, 401, 402, 403, 429, 500):
            self.response.status_code = status
            response = self.lookup()
            self.assertEqual(response.status_code, 502)
            self.assertNotIn(API_KEY.encode(), response.content)
        for error in (
            requests.ConnectTimeout,
            requests.ReadTimeout,
            requests.ConnectionError,
        ):
            self.request.side_effect = error(API_KEY)
            response = self.lookup()
            self.assertEqual(response.status_code, 502)
            self.assertNotIn(API_KEY.encode(), response.content)
        self.assertEqual(self.request.call_count, 9)

    def test_rejects_bad_payloads(self):
        for body in (
            b"",
            b"bad",
            b'{"success":false,"metadata":{"title":"blocked"}}',
            b'{"error":"blocked","metadata":{"title":"bad"}}',
            b"{}",
            b'{"metadata":null}',
            b'{"metadata":{"title":42}}',
            b'{"metadata":{"title":"test-only-key"}}',
            b" " * 2_000_001 + b'{"metadata":{"title":"large"}}',
        ):
            self.response.iter_content.return_value = [body]
            self.assertEqual(self.lookup().status_code, 502)
        self.response.headers["Content-Encoding"] = "gzip"
        self.response.iter_content.return_value = [
            b'{"metadata":{"title":"compressed"}}'
        ]
        self.assertEqual(self.lookup().status_code, 502)

    def test_partial_metadata_and_key_rotation(self):
        self.response.iter_content.return_value = [
            json.dumps({"metadata": {"title": "É" * 600}}).encode()
        ]
        self.assertEqual(self.lookup().json(), {"title": "É" * 512, "description": ""})

        def rotate(**kwargs):
            self.enterContext(self.settings(LD_CONTEXT_DEV_API_KEY="changed"))
            yield b'{"metadata":{"title":"stale"}}'

        self.response.iter_content.side_effect = rotate
        self.assertEqual(self.lookup().status_code, 502)
