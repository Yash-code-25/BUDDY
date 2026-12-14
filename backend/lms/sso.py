"""Sign-in links from the LMS.

The LMS server makes a token for one person and opens /api/lms/sso/?token=<token> in its page. The
token is two base64url parts (no padding) joined by a dot:

    payload   JSON: {"sub": "<LMS learner id>", "role": "joiner" | "buddy", "exp": <unix seconds>}
              or, for an LMS admin (Super Admin, brand admin): {"sub": "<their email>", "role": "admin", ...}
    signature HMAC-SHA256 of the payload part (its base64url text), keyed with LMS_SSO_SECRET

A token is good until `exp`, and `exp` may be at most MAX_AGE seconds ahead, so a link that leaks
(a log, the browser history) is useless a minute later. Plain HMAC keeps it easy to make from the
LMS's own language.
"""
import base64
import hashlib
import hmac
import json
import time

MAX_AGE = 120  # seconds
ROLES = ("joiner", "buddy", "admin")


class BadToken(Exception):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload_part: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode(), payload_part.encode(), hashlib.sha256).digest())


def make_token(lms_user_id: str, role: str, secret: str, now=None, ttl=60) -> str:
    """What the LMS does (and what the tests use)."""
    exp = int((now if now is not None else time.time()) + ttl)
    part = _b64(json.dumps({"sub": lms_user_id, "role": role, "exp": exp}, separators=(",", ":")).encode())
    return f"{part}.{_sign(part, secret)}"


def read_token(token: str, secret: str, now=None) -> dict:
    """The payload of a good token. Anything else raises BadToken."""
    if not secret:
        raise BadToken("COMPASS has no LMS_SSO_SECRET set")
    part, dot, signature = (token or "").partition(".")
    if not dot or not hmac.compare_digest(signature.encode(), _sign(part, secret).encode()):
        raise BadToken("bad signature")
    try:
        payload = json.loads(_unb64(part))
        sub, role, exp = str(payload["sub"]).strip(), payload["role"], int(payload["exp"])
    except (ValueError, KeyError, TypeError):
        raise BadToken("bad payload")
    now = int(now if now is not None else time.time())
    if not sub or role not in ROLES:
        raise BadToken("bad payload")
    if exp <= now:
        raise BadToken("expired")
    if exp > now + MAX_AGE:
        raise BadToken("lasts too long")
    return {"sub": sub, "role": role, "exp": exp}
