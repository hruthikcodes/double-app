"""Instagram API (with Instagram login): who runs an account, its followers, and a post's numbers.
Read-only: NextBanyan never posts or sees messages.

Off until both INSTAGRAM_* settings in backend/.env have a value (docs/CONNECTIONS.md). People log
in on instagram.com and come back with a code, which only our server can swap for an access token.
"""

import base64
import hashlib
import hmac
import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core import clock
from app.core.config import get_settings

log = logging.getLogger("double.instagram")
# httpx logs full addresses, and Instagram wants the access token in the address.
logging.getLogger("httpx").setLevel(logging.WARNING)

LOGIN_URL = "https://www.instagram.com/oauth/authorize"
CODE_URL = "https://api.instagram.com/oauth/access_token"
GRAPH_URL = "https://graph.instagram.com"
VERSION = "v27.0"
SCOPES = "instagram_business_basic,instagram_business_manage_insights"
TIMEOUT_SECONDS = 10
MEDIA_PAGES = 4  # of 50 posts each: where to look for a post
METRICS = ("views", "reach", "shares", "likes")
_SHORTCODE = re.compile(r"instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([\w-]+)")

# Why the last call failed because of our setup, for Admin → Settings → Connections.
last_problem: str | None = None


class InstagramError(Exception):
    """`expired`: this person's access ended, and only they can bring it back by logging in.
    `down`: Instagram can't be reached at all, so there's no point in trying others now."""

    def __init__(self, message: str, *, expired: bool = False, down: bool = False) -> None:
        super().__init__(message)
        self.expired, self.down = expired, down


@dataclass(frozen=True)
class Token:
    value: str
    expires_at: datetime


@dataclass(frozen=True)
class Account:
    user_id: str
    login_id: str  # Meta uses this one when someone removes our app
    username: str
    followers: int | None


def enabled() -> bool:
    s = get_settings()
    return bool(s.instagram_app_id and s.instagram_app_secret)


def login_url(return_to: str, state: str) -> str:
    query = {
        "client_id": get_settings().instagram_app_id,
        "redirect_uri": return_to,
        "response_type": "code",
        "scope": SCOPES,
        "state": state,
        "force_reauth": "true",  # so people with several accounts can choose
    }
    return f"{LOGIN_URL}?{urlencode(query)}"


def token_for(code: str, return_to: str) -> Token:
    s = get_settings()
    data = _call(
        "POST",
        CODE_URL,
        data={
            "client_id": s.instagram_app_id,
            "client_secret": s.instagram_app_secret,
            "grant_type": "authorization_code",
            "redirect_uri": return_to,
            "code": code.removesuffix("#_"),
        },
    )
    inner = data.get("data")
    first = inner[0] if isinstance(inner, list) and inner else data
    return _token(  # the first token lasts an hour; swap it for one that lasts 60 days
        _call(
            "GET",
            f"{GRAPH_URL}/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": s.instagram_app_secret,
                "access_token": _text(first, "access_token"),
            },
        )
    )


def renew(token: str) -> Token:
    """Another 60 days. Works from a day after the token was made until it expires."""
    params = {"grant_type": "ig_refresh_token", "access_token": token}
    return _token(_call("GET", f"{GRAPH_URL}/refresh_access_token", params=params))


def account(token: str) -> Account:
    data = _call(
        "GET",
        f"{GRAPH_URL}/{VERSION}/me",
        params={"fields": "id,user_id,username,followers_count", "access_token": token},
    )
    followers = data.get("followers_count")
    return Account(
        user_id=_text(data, "user_id"),
        login_id=str(data.get("id") or _text(data, "user_id")),
        username=_text(data, "username").lower(),
        followers=int(followers) if isinstance(followers, int) else None,
    )


def shortcode(post_url: str) -> str | None:
    found = _SHORTCODE.search(post_url)
    return found.group(1) if found else None


def find_post(token: str, user_id: str, code: str) -> str | None:
    """The id of one of this account's own posts, from the code in its address."""
    for media in _recent_media(token, user_id):
        if code in (media.get("shortcode"), shortcode(str(media.get("permalink") or ""))):
            return str(media["id"]) if media.get("id") else None
    return None


def _recent_media(token: str, user_id: str) -> Iterator[dict[str, Any]]:
    params = {"fields": "id,permalink,shortcode", "limit": "50", "access_token": token}
    for _ in range(MEDIA_PAGES):
        data = _call("GET", f"{GRAPH_URL}/{VERSION}/{user_id}/media", params=params)
        yield from (m for m in data.get("data") or [] if isinstance(m, dict))
        after = ((data.get("paging") or {}).get("cursors") or {}).get("after")
        if not after or not (data.get("paging") or {}).get("next"):
            return
        params = params | {"after": str(after)}


def post_numbers(token: str, media_id: str) -> dict[str, int]:
    """Views, reach, shares and likes; up to 48 hours behind, says Meta."""
    data = _call(
        "GET",
        f"{GRAPH_URL}/{VERSION}/{media_id}/insights",
        params={"metric": ",".join(METRICS), "access_token": token},
    )
    numbers: dict[str, int] = {}
    for item in data.get("data") or []:
        try:
            name, value = item["name"], item["values"][0]["value"]
        except (KeyError, IndexError, TypeError):
            continue
        if name in METRICS and isinstance(value, int) and value >= 0:
            numbers[name] = value
    return numbers


def read_signed_request(signed: str) -> dict[str, Any] | None:
    """What Meta sends when someone removes our app: `signature.payload`. An app has two secrets,
    and Meta's documentation doesn't say which one signs this, so either will do."""
    signature, _, payload = signed.partition(".")
    s = get_settings()
    try:
        given, data = _unpack(signature), json.loads(_unpack(payload))
    except ValueError:
        return None
    for secret in filter(None, (s.instagram_app_secret, s.meta_app_secret)):
        ours = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()
        if hmac.compare_digest(given, ours):
            return data if isinstance(data, dict) else None
    return None


def _unpack(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _token(data: dict[str, Any]) -> Token:
    lifetime = data.get("expires_in")
    seconds = lifetime if isinstance(lifetime, int) and lifetime > 0 else 3600
    return Token(_text(data, "access_token"), clock.now() + timedelta(seconds=seconds))


def _text(data: Any, key: str) -> str:
    value = data.get(key) if isinstance(data, dict) else None
    if not value:
        raise InstagramError(f"no {key} in the answer")
    return str(value)


def _call(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    """Errors never include the address or what we sent: both hold secrets."""
    global last_problem
    try:
        res = httpx.request(method, url, timeout=TIMEOUT_SECONDS, **kwargs)
        data = res.json()
    except httpx.HTTPError as exc:
        last_problem = f"Instagram can't be reached ({type(exc).__name__})."
        raise InstagramError(last_problem, down=True) from None
    except ValueError:
        raise InstagramError(f"unexpected answer ({res.status_code})") from None
    if res.is_success and isinstance(data, dict):
        last_problem = None
        return data
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        code, message = error.get("code"), str(error.get("message") or "")
    else:  # the login address answers in another shape
        body = data if isinstance(data, dict) else {}
        code, message = body.get("code"), str(body.get("error_message") or "")
    problem = f"error {code or res.status_code}: {message or 'no reason given'}"[:300]
    if code == 101 or "client secret" in message.lower() or "platform app" in message.lower():
        last_problem = problem  # our app id or secret is wrong
    log.warning("Instagram: %s", problem)
    raise InstagramError(problem, expired=code == 190)
