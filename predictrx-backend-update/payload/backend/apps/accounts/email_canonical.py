"""Canonical form of an email address, used to enforce "one email = one account" (roadmap #13).

Rules (the only ones the roadmap fixes):
  * every address: trim whitespace, lower-case
  * gmail.com / googlemail.com: dots in the local part are ignored, everything after "+" is ignored,
    and googlemail.com is the same mailbox as gmail.com
Other domains are only trimmed and lower-cased: dots and "+" can be significant there, so they are NOT touched.
"""

GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def canonical_email(email: str) -> str:
    value = (email or "").strip().lower()
    local, sep, domain = value.rpartition("@")
    if not sep or not local or not domain:
        return value  # not a usable address: leave it to the field validators
    if domain in GMAIL_DOMAINS:
        stripped = local.split("+", 1)[0].replace(".", "")
        if not stripped:  # e.g. "+x@gmail.com": nothing left, keep the lower-cased value
            return value
        local, domain = stripped, "gmail.com"
    return f"{local}@{domain}"
