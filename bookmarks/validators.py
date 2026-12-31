import re

from django.conf import settings
from django.core import validators


class BookmarkURLValidator(validators.URLValidator):
    """
    Extends default Django URLValidator and cancels validation if it is disabled in settings.
    This allows to switch URL validation on/off dynamically which helps with testing

    Django's host pattern only allows letters, digits and hyphens inside a
    label, so real hosts such as a_pollett.tripod.com or changy-.github.io
    are rejected. Allow underscores inside labels and a hyphen at the end
    of a label, and keep the rest of Django's pattern unchanged.
    """

    _ul = "\u00a1-\uffff"  # Unicode letters range (must not be a raw string).
    hostname_re = (
        r"[a-z" + _ul + r"0-9](?:[a-z" + _ul + r"0-9_-]{0,61}[a-z" + _ul + r"0-9_-])?"
    )
    domain_re = r"(?:\.(?!-)[a-z" + _ul + r"0-9_-]{1,63})*"
    host_re = (
        "(" + hostname_re + domain_re + validators.URLValidator.tld_re + "|localhost)"
    )
    regex = re.compile(
        r"^(?:[a-z0-9.+-]*)://"  # scheme is validated separately
        r"(?:[^\s:@/]+(?::[^\s:@/]*)?@)?"  # user:pass authentication
        r"(?:"
        + validators.URLValidator.ipv4_re
        + "|"
        + validators.URLValidator.ipv6_re
        + "|"
        + host_re
        + ")"
        r"(?::[0-9]{1,5})?"  # port
        r"(?:[/?#][^\s]*)?"  # resource path
        r"\Z",
        re.IGNORECASE,
    )

    def __call__(self, value):
        if settings.LD_DISABLE_URL_VALIDATION:
            return

        super().__call__(value)
