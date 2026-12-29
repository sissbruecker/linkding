from django.conf import settings
from mozilla_django_oidc.auth import OIDCAuthenticationBackend


class LinkdingOIDCAuthenticationBackend(OIDCAuthenticationBackend):
    def filter_users_by_claims(self, claims):
        users = super().filter_users_by_claims(claims)
        if users.exists():
            return users

        if settings.OIDC_USERNAME_CLAIM != "email" and claims.get(
            settings.OIDC_USERNAME_CLAIM
        ):
            username = self.get_username(claims)
            if username:
                return self.UserModel.objects.filter(username=username)

        return users

    def update_user(self, user, claims):
        email = claims.get("email")
        if email and user.email != email:
            user.email = email
            user.save(update_fields=["email"])
        return user
