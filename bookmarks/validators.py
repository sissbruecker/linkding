import re

from django.conf import settings
from django.core import validators


class BookmarkURLValidator(validators.URLValidator):
    """
    Extends default Django URLValidator and cancels validation if it is disabled in settings.
    This allows to switch URL validation on/off dynamically which helps with testing
    """

    # Django only permits dotted domains and localhost. Include a valid
    # single-label hostname for local DNS names such as raspberry or rpi.
    host_re = (
        "("
        + validators.URLValidator.hostname_re
        + validators.URLValidator.domain_re
        + validators.URLValidator.tld_re
        + "|"
        + validators.URLValidator.hostname_re
        + "|localhost)"
    )
    regex = re.compile(
        r"^(?:[a-z0-9.+-]*)://"
        r"(?:[^\s:@/]+(?::[^\s:@/]*)?@)?"
        r"(?:"
        + validators.URLValidator.ipv4_re
        + "|"
        + validators.URLValidator.ipv6_re
        + "|"
        + host_re
        + ")"
        r"(?::[0-9]{1,5})?"
        r"(?:[/?#][^\s]*)?"
        r"\Z",
        re.IGNORECASE,
    )

    def __call__(self, value):
        if settings.LD_DISABLE_URL_VALIDATION:
            return

        super().__call__(value)
