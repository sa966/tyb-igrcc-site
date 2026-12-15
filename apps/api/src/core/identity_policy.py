"""Who may sign up: real people with real email addresses.

Checks a new account's email and name before it is created (and a name a
player changes later). Throwaway inboxes, reserved test domains and obvious
test / fake / placeholder names are refused; staff-created accounts are not
checked here. Each function returns a player-facing message, or None.
"""

import re
import unicodedata
from typing import Optional

EMAIL_MESSAGE = "Please use your own personal email address."
NAME_MESSAGE = "Please enter your real first and last name."

_EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}@([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}$")

# Reserved for documentation/testing (RFC 2606 / 6761) and never real inboxes.
_RESERVED_TLDS = {"test", "example", "invalid", "localhost", "local", "internal", "lan"}
_RESERVED_DOMAINS = {"example.com", "example.net", "example.org", "test.com", "test.org", "email.com", "domain.com", "mail.test"}

# Throwaway inbox services (the common ones; matched on the domain and its parents).
_DISPOSABLE = set("""
10minutemail.com 10minutemail.net 20minutemail.com 33mail.com anonbox.net anonymbox.com burnermail.io
discard.email discardmail.com dispostable.com dropmail.me emailondeck.com emailfake.com fakeinbox.com
fakemail.net fakemailgenerator.com getairmail.com getnada.com guerrillamail.biz guerrillamail.com
guerrillamail.de guerrillamail.info guerrillamail.net guerrillamail.org guerrillamailblock.com harakirimail.com
inboxkitten.com incognitomail.org jetable.org mail-temp.com mail.tm mail7.io mailcatch.com maildrop.cc
mailinator.com mailinator.net mailinator2.com mailnesia.com mailpoof.com mailsac.com mintemail.com
moakt.com mohmal.com mvrht.net mytemp.email nada.email nwldx.com sharklasers.com spam4.me spamgourmet.com
spambox.us temp-mail.io temp-mail.org tempail.com tempinbox.com tempmail.dev tempmail.net tempmail.plus
tempmailo.com tempmailaddress.com tempr.email throwawaymail.com tmail.ws tmpmail.net tmpmail.org trashmail.com
trashmail.de trashmail.net trbvm.com wegwerfmail.de yopmail.com yopmail.fr yopmail.net zetmail.com
emailtemporanea.net fexpost.com fexbox.org inboxbear.com luxusmail.org minuteinbox.com spamdecoy.net
""".split())

# Words that mark a test, fake or placeholder identity rather than a person.
_FAKE_WORDS = {
    "test", "tests", "tester", "testing", "testuser", "fake", "dummy", "demo", "sample", "example",
    "placeholder", "temp", "trash", "spam", "junk", "null", "undefined", "none", "nobody", "noreply",
    "donotreply", "asdf", "qwerty", "qwertyuiop", "zxcv", "foo", "bar", "foobar", "lorem", "ipsum",
    "user", "username", "admin", "anonymous", "unknown", "xxx", "abc", "abcd", "abcdef", "aaa", "bot",
}
# Prefixes that are never the start of a real name or personal address.
_FAKE_PREFIXES = ("test", "fake", "dummy", "asdf", "qwert", "zxcv", "lorem", "noreply")
_KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890")
# Real names and words that happen to start like a fake one.
_REAL_WORDS = {"testimony", "testament"}


def _words(text: str) -> list:
    return [w for w in re.split(r"[^a-z]+", text.lower()) if w]


def _looks_fake(word: str) -> bool:
    if word in _REAL_WORDS:
        return False
    if word in _FAKE_WORDS or word.startswith(_FAKE_PREFIXES):
        return True
    if len(word) >= 4 and len(set(word)) == 1:  # "aaaa"
        return True
    return len(word) >= 4 and any(word in row for row in _KEYBOARD_ROWS)  # "asdf", "hjkl"


def has_valid_email_format(email: Optional[str]) -> bool:
    value = (email or "").strip()
    return bool(_EMAIL.fullmatch(value)) and ".." not in value


def email_problem(email: Optional[str]) -> Optional[str]:
    value = (email or "").strip()
    if not has_valid_email_format(value):
        return "That email address doesn't look right. Double-check it and try again."
    local, domain = value.lower().rsplit("@", 1)
    labels = domain.split(".")
    if labels[-1] in _RESERVED_TLDS or domain in _RESERVED_DOMAINS:
        return EMAIL_MESSAGE
    if any(".".join(labels[i:]) in _DISPOSABLE for i in range(len(labels) - 1)):
        return EMAIL_MESSAGE
    # Plus-addressing ("name+golf@") is a real inbox; judge the part before it.
    if any(_looks_fake(w) for w in _words(local.split("+", 1)[0])):
        return EMAIL_MESSAGE
    return None


def name_problem(*names: Optional[str]) -> Optional[str]:
    for name in names:
        value = unicodedata.normalize("NFKC", (name or "").strip())
        letters = [c for c in value if c.isalpha()]
        # Letters plus the spaces, hyphens, apostrophes, dots and commas
        # (", SAN") real names use.
        if len(letters) < 2 or any(not (c.isalpha() or c in " -'.’,") for c in value):
            return NAME_MESSAGE
        if any(_looks_fake(w) for w in _words(value)):
            return NAME_MESSAGE
    return None
