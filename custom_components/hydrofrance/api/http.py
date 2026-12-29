"""Bounded asynchronous transport using an injected aiohttp-compatible session."""
from __future__ import annotations

import asyncio
import json
import unicodedata
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

from .user_agent import USER_AGENT

MAX_LINK_LENGTH = 2048
MAX_ERROR_TEXT = 200
MAX_COMBINING_RUN = 2


def bounded_text(value: Any, limit: int = MAX_ERROR_TEXT) -> str:
    """Text made safe for an exception message or a log line (#203).

    Control, format and separator characters (newlines included) become one
    space, blanks are collapsed, combining marks are kept two in a row at most
    and the result is cut to ``limit`` characters. Only the first ``4 * limit``
    characters are read, so a huge value costs no more than a short one.
    """
    if limit < 4:
        raise ValueError("limit too small")
    if not isinstance(value, str):
        return ""
    scan = 4 * limit
    out: list[str] = []
    gap = False
    marks = 0
    for char in value[:scan]:
        category = unicodedata.category(char)
        if category[0] in "CZ" or char.isspace():
            gap, marks = bool(out), 0
            continue
        if category[0] == "M":
            if marks >= MAX_COMBINING_RUN:
                continue
            marks += 1
        else:
            marks = 0
        if gap:
            out.append(" ")
            gap = False
        out.append(char)
        if len(out) > limit:
            break
    text = "".join(out)
    if len(text) > limit or (len(value) > scan and text):
        return text[:limit - 3] + "..."
    return text


class ApiError(Exception):
    """Base transport error."""


class ApiUnavailable(ApiError):
    """Transient upstream failure."""


class RateLimited(ApiUnavailable):
    """Upstream rate limit."""

    def __init__(self, retry_after: float | None = None):
        super().__init__("Upstream rate limited")
        self.retry_after = retry_after


class ApiResponseError(ApiError):
    """Unexpected status or response schema."""

    def __init__(self, message: str = "Unexpected upstream response", *,
                 status: int | None = None):
        # Messages may embed upstream text: always bounded before any log.
        super().__init__(bounded_text(message, 2 * MAX_ERROR_TEXT))
        self.status = status


def retry_delay(value: str | None) -> float | None:
    if not value:
        return None
    try:
        seconds = float(value)
        if 0 <= seconds < float("inf"):
            return seconds
        return None
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                return None
            return max(0.0, (date - datetime.now(UTC)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return None


def _approved_url(url: str, hosts: frozenset[str]) -> bool:
    """HTTPS on an allowed host, default port, no credentials and no fragment.

    Checked on the raw text too: an empty user (``@host``), port (``host:``) or
    fragment (``#``) is refused although ``urlsplit`` reports it as absent.
    """
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    return (parsed.scheme == "https" and parsed.hostname in hosts
            and "@" not in parsed.netloc and not parsed.netloc.endswith(":")
            and port in (None, 443) and "#" not in url)


def approved_link(value: Any, allowed_hosts: frozenset[str]) -> str | None:
    """An upstream link safe to expose (attribute, notification), else None; never raises.

    Rule for every link taken from an upstream payload (#203).
    Validated as received, never trimmed: surrounding blanks refuse the link.
    Percent-encoded bytes in the path are kept as they are (still encoded).
    """
    if (not isinstance(value, str) or not value or len(value) > MAX_LINK_LENGTH
            or any(unicodedata.category(char)[0] in "CZ" for char in value)
            or not _approved_url(value, allowed_hosts)):
        return None
    return value


class JsonClient:
    """Never owns or closes the supplied shared HTTP session.

    Every request names HydroFrance in its User-Agent (#239), so providers can
    recognise and contact the integration. The header is set per request and
    replaces the shared session's generic one for these requests only. Only
    ``fetch`` takes headers, for a key chosen by the user. ``user_agent`` exists for tests: production code
    keeps the default, a public constant without any installation data.
    """

    def __init__(self, session: Any, *, allowed_hosts: frozenset[str],
                 timeout: float = 25.0, max_bytes: int = 2_000_000,
                 attempts: int = 3, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 transport_errors: tuple[type[Exception], ...] = (),
                 user_agent: str = USER_AGENT) -> None:
        if not (0 < timeout <= 120 and 0 < max_bytes <= 10_000_000 and 1 <= attempts <= 3):
            raise ValueError("Invalid transport bounds")
        self._session = session
        self._hosts = allowed_hosts
        self._timeout = timeout
        self._max_bytes = max_bytes
        self._attempts = attempts
        self._sleep = sleep
        self._transport_errors: tuple[type[Exception], ...] = transport_errors
        self._user_agent = user_agent

    def _validate_url(self, url: str) -> None:
        if not _approved_url(url, self._hosts):
            raise ValueError("Unapproved upstream URL")

    async def get(self, url: str, params: Mapping[str, str | int | float] | None = None) -> Any:
        body = await self._get_body(url, params, ("application/json",), "json")
        try:
            return json.loads(body)
        except (ValueError, UnicodeError) as exc:
            raise ApiResponseError("Invalid JSON response") from exc

    async def get_xml(
        self, url: str, params: Mapping[str, str | int | float] | None = None,
    ) -> bytes:
        """Fetch bounded XML through the same HTTPS policy as JSON."""
        return await self._get_body(url, params, ("application/xml", "text/xml"), "xml")

    async def _get_body(
        self, url: str, params: Mapping[str, str | int | float] | None,
        accepted: tuple[str, ...], codec: str,
    ) -> bytes:
        return (await self._fetch(url, params, accepted, codec, (200, 206), {}))[1]

    async def fetch(
        self, url: str, params: Mapping[str, str | int | float] | None = None, *,
        accepted: tuple[str, ...], statuses: tuple[int, ...], headers: Mapping[str, str],
    ) -> tuple[int, bytes]:
        """Status and body, for a provider that needs a key or other statuses (#63).

        Same host list, bounds and no redirects: the headers never leave the
        approved hosts. They are not part of any error message.
        """
        return await self._fetch(url, params, accepted, "expected", statuses, headers)

    async def _fetch(
        self, url: str, params: Mapping[str, str | int | float] | None,
        accepted: tuple[str, ...], codec: str, statuses: tuple[int, ...],
        extra_headers: Mapping[str, str],
    ) -> tuple[int, bytes]:
        self._validate_url(url)
        retryable: tuple[type[BaseException], ...] = (
            TimeoutError, OSError, ApiUnavailable, *self._transport_errors,
        )
        for attempt in range(self._attempts):
            try:
                async with asyncio.timeout(self._timeout):
                    headers = {
                        "Accept": ", ".join(accepted), **extra_headers, "User-Agent": self._user_agent,
                    }
                    async with self._session.get(url, params=params, allow_redirects=False,
                                                 headers=headers) as response:
                        if response.status == 429:
                            raise RateLimited(retry_delay(response.headers.get("Retry-After")))
                        if response.status >= 500 or response.status == 408:
                            raise ApiUnavailable("Transient upstream HTTP error")
                        if response.status not in statuses:
                            raise ApiResponseError(
                                f"Unexpected HTTP status {response.status}", status=response.status)
                        if response.status == 204:
                            return 204, b""
                        media = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
                        if media not in accepted and not media.endswith(f"+{codec}"):
                            raise ApiResponseError(f"Expected {codec.upper()} response")
                        body = bytearray()
                        async for chunk in response.content.iter_chunked(65536):
                            body.extend(chunk)
                            if len(body) > self._max_bytes:
                                raise ApiResponseError("Response exceeds size limit")
                        return response.status, bytes(body)
            except RateLimited:
                # The coordinator must honor Retry-After; no immediate retry storm.
                raise
            except retryable as exc:
                if attempt + 1 == self._attempts:
                    raise ApiUnavailable("Upstream request failed") from exc
                await self._sleep(float(2 ** attempt))
        raise AssertionError("Unreachable retry state")
