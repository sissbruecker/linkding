import importlib
import os

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import URLResolver

from bookmarks import utils
from bookmarks.oidc import LinkdingOIDCAuthenticationBackend


class OidcSupportTest(TestCase):
    def test_should_not_add_oidc_urls_by_default(self):
        urls_module = importlib.import_module("bookmarks.urls")
        importlib.reload(urls_module)
        oidc_url_found = any(
            isinstance(urlpattern, URLResolver) and urlpattern.pattern._route == "oidc/"
            for urlpattern in urls_module.urlpatterns
        )

        self.assertFalse(oidc_url_found)

    @override_settings(LD_ENABLE_OIDC=True)
    def test_should_add_oidc_urls_when_enabled(self):
        urls_module = importlib.import_module("bookmarks.urls")
        importlib.reload(urls_module)
        oidc_url_found = any(
            isinstance(urlpattern, URLResolver) and urlpattern.pattern._route == "oidc/"
            for urlpattern in urls_module.urlpatterns
        )

        self.assertTrue(oidc_url_found)

    def test_should_not_add_oidc_authentication_backend_by_default(self):
        base_settings = importlib.import_module("bookmarks.settings.base")
        importlib.reload(base_settings)

        self.assertListEqual(
            ["django.contrib.auth.backends.ModelBackend"],
            base_settings.AUTHENTICATION_BACKENDS,
        )

    def test_should_add_oidc_authentication_backend_when_enabled(self):
        os.environ["LD_ENABLE_OIDC"] = "True"
        base_settings = importlib.import_module("bookmarks.settings.base")
        importlib.reload(base_settings)

        self.assertListEqual(
            [
                "django.contrib.auth.backends.ModelBackend",
                "bookmarks.oidc.LinkdingOIDCAuthenticationBackend",
            ],
            base_settings.AUTHENTICATION_BACKENDS,
        )
        del os.environ["LD_ENABLE_OIDC"]  # Remove the temporary environment variable

    def test_default_settings(self):
        os.environ["LD_ENABLE_OIDC"] = "True"
        base_settings = importlib.import_module("bookmarks.settings.base")
        importlib.reload(base_settings)

        self.assertEqual(True, base_settings.OIDC_VERIFY_SSL)
        self.assertEqual("openid email profile", base_settings.OIDC_RP_SCOPES)
        self.assertEqual("email", base_settings.OIDC_USERNAME_CLAIM)

        del os.environ["LD_ENABLE_OIDC"]  # Remove the temporary environment variable

    @override_settings(LD_ENABLE_OIDC=True, OIDC_USERNAME_CLAIM="email")
    def test_username_should_use_email_by_default(self):
        claims = {
            "email": "test@example.com",
            "name": "test name",
            "given_name": "test given name",
            "preferred_username": "test preferred username",
            "nickname": "test nickname",
            "groups": [],
        }

        username = utils.generate_username(claims["email"], claims)

        self.assertEqual(claims["email"], username)

    @override_settings(LD_ENABLE_OIDC=True, OIDC_USERNAME_CLAIM="preferred_username")
    def test_username_should_use_custom_claim(self):
        claims = {
            "email": "test@example.com",
            "name": "test name",
            "given_name": "test given name",
            "preferred_username": "test preferred username",
            "nickname": "test nickname",
            "groups": [],
        }

        username = utils.generate_username(claims["email"], claims)

        self.assertEqual(claims["preferred_username"], username)

    @override_settings(LD_ENABLE_OIDC=True, OIDC_USERNAME_CLAIM="nonexistant_claim")
    def test_username_should_fallback_to_email_for_non_existing_claim(self):
        claims = {
            "email": "test@example.com",
            "name": "test name",
            "given_name": "test given name",
            "preferred_username": "test preferred username",
            "nickname": "test nickname",
            "groups": [],
        }

        username = utils.generate_username(claims["email"], claims)

        self.assertEqual(claims["email"], username)

    @override_settings(LD_ENABLE_OIDC=True, OIDC_USERNAME_CLAIM="preferred_username")
    def test_username_should_fallback_to_email_for_empty_claim(self):
        claims = {
            "email": "test@example.com",
            "name": "test name",
            "given_name": "test given name",
            "preferred_username": "",
            "nickname": "test nickname",
            "groups": [],
        }

        username = utils.generate_username(claims["email"], claims)

        self.assertEqual(claims["email"], username)

    @override_settings(LD_ENABLE_OIDC=True, OIDC_USERNAME_CLAIM="preferred_username")
    def test_username_should_be_normalized(self):
        claims = {
            "email": "test@example.com",
            "name": "test name",
            "given_name": "test given name",
            "preferred_username": "ＮｏｒｍａｌｉｚｅｄＵｓｅｒ",
            "nickname": "test nickname",
            "groups": [],
        }

        username = utils.generate_username(claims["email"], claims)

        self.assertEqual("NormalizedUser", username)

    @override_settings(
        LD_ENABLE_OIDC=True,
        OIDC_OP_TOKEN_ENDPOINT="https://example.com/token",
        OIDC_OP_USER_ENDPOINT="https://example.com/userinfo",
        OIDC_RP_CLIENT_ID="client-id",
        OIDC_RP_CLIENT_SECRET="client-secret",
        OIDC_USERNAME_CLAIM="preferred_username",
        OIDC_USERNAME_ALGO="bookmarks.utils.generate_username",
        OIDC_CREATE_USER=True,
    )
    def test_should_match_existing_user_by_username_when_email_changes(self):
        existing_user = User.objects.create_user(
            username="alice", email="old@example.com"
        )
        backend = LinkdingOIDCAuthenticationBackend()
        claims = {
            "email": "new@example.com",
            "preferred_username": "alice",
        }

        with patch.object(backend, "get_userinfo", return_value=claims):
            authenticated_user = backend.get_or_create_user("access", "id", {})

        self.assertEqual(existing_user.pk, authenticated_user.pk)
        existing_user.refresh_from_db()
        self.assertEqual("new@example.com", existing_user.email)
        self.assertEqual(1, User.objects.filter(username="alice").count())

    @override_settings(
        LD_ENABLE_OIDC=True,
        OIDC_OP_TOKEN_ENDPOINT="https://example.com/token",
        OIDC_OP_USER_ENDPOINT="https://example.com/userinfo",
        OIDC_RP_CLIENT_ID="client-id",
        OIDC_RP_CLIENT_SECRET="client-secret",
        OIDC_USERNAME_CLAIM="preferred_username",
        OIDC_USERNAME_ALGO="bookmarks.utils.generate_username",
        OIDC_CREATE_USER=True,
    )
    def test_should_prefer_email_match_over_username_fallback(self):
        existing_user = User.objects.create_user(
            username="alice_local", email="alice@example.com"
        )
        backend = LinkdingOIDCAuthenticationBackend()
        claims = {
            "email": "alice@example.com",
            "preferred_username": "alice",
        }

        with patch.object(backend, "get_userinfo", return_value=claims):
            authenticated_user = backend.get_or_create_user("access", "id", {})

        self.assertEqual(existing_user.pk, authenticated_user.pk)

    @override_settings(
        LD_ENABLE_OIDC=True,
        OIDC_OP_TOKEN_ENDPOINT="https://example.com/token",
        OIDC_OP_USER_ENDPOINT="https://example.com/userinfo",
        OIDC_RP_CLIENT_ID="client-id",
        OIDC_RP_CLIENT_SECRET="client-secret",
        OIDC_USERNAME_CLAIM="email",
        OIDC_USERNAME_ALGO="bookmarks.utils.generate_username",
    )
    def test_should_not_fallback_to_username_when_username_claim_is_email(self):
        User.objects.create_user(username="new@example.com", email="other@example.com")
        backend = LinkdingOIDCAuthenticationBackend()
        claims = {"email": "new@example.com"}

        users = backend.filter_users_by_claims(claims)

        self.assertEqual(0, users.count())
