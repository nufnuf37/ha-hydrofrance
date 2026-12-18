"""Read department files from a public DIS archive using bounded HTTP ranges."""

import asyncio
import csv
import io
import re
from datetime import date
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile, ZipInfo

from .http import ApiResponseError, ApiUnavailable, JsonClient, RateLimited, retry_delay

_TAIL_BYTES = 65557
_MEMBER_OVERHEAD = 131100
_MAX_COMPRESSED = 16_000_000
_MAX_UNCOMPRESSED = 80_000_000
_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
CATALOG_URL = (
    "https://www.data.gouv.fr/api/1/datasets/"
    "resultats-du-controle-sanitaire-de-leau-distribuee-commune-par-commune/"
)


async def archive_urls(http: JsonClient, years: set[int]) -> dict[int, str]:
    """Resolve the current official resource URL for each requested edition."""
    catalog = await http.get(CATALOG_URL)
    if not isinstance(catalog, dict) or not isinstance(catalog.get("resources"), list):
        raise ApiResponseError("Invalid DIS archive catalog")
    resources = {
        row["title"]: row["url"] for row in catalog["resources"]
        if isinstance(row, dict) and isinstance(row.get("title"), str)
        and isinstance(row.get("url"), str)
    }
    try:
        return {year: resources[f"dis-{year}-dept.zip"] for year in years}
    except KeyError as exc:
        raise ApiResponseError("Missing departmental archive in DIS catalog") from exc


class _ArchiveRanges(io.RawIOBase):
    """Seek within ranges already fetched from one version of an archive."""

    def __init__(self, total: int, ranges: dict[int, bytes]):
        self.total = total
        self.ranges = ranges
        self.position = 0

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        origin = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.total}
        position = origin[whence] + offset
        if position < 0:
            raise OSError("Negative DIS archive seek")
        self.position = position
        return position

    def read(self, size=-1):
        stop = self.total if size < 0 else min(self.total, self.position + size)
        if stop <= self.position:
            return b""
        for start, data in self.ranges.items():
            if start <= self.position < start + len(data) and stop <= start + len(data):
                result = data[self.position - start:stop - start]
                self.position = stop
                return result
        raise OSError("DIS archive range is missing")

    def seekable(self):
        return True


async def _get_range(session, url, request_range, limit, version=None):
    headers = {"Range": f"bytes={request_range}", "Accept-Encoding": "identity"}
    if version is not None:
        headers["If-Match"] = version
    try:
        async with asyncio.timeout(30):
            async with session.get(url, headers=headers, allow_redirects=False) as response:
                if response.status == 429:
                    raise RateLimited(retry_delay(response.headers.get("Retry-After")))
                if response.status >= 500 or response.status == 408:
                    raise ApiUnavailable("DIS archive unavailable")
                match = _RANGE.fullmatch(response.headers.get("Content-Range", ""))
                etag = response.headers.get("ETag", "")
                if response.status != 206 or not match or not etag.startswith('"'):
                    raise ApiResponseError("Expected a versioned DIS archive range")
                if version is not None and version != etag:
                    raise ApiResponseError("DIS archive changed during download")
                start, end, total = map(int, match.groups())
                if not 0 <= start <= end < total or end - start + 1 > limit:
                    raise ApiResponseError("Invalid DIS archive range")
                payload = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    payload.extend(chunk)
                    if len(payload) > end - start + 1:
                        raise ApiResponseError("DIS archive range exceeds declared size")
                if len(payload) != end - start + 1:
                    raise ApiResponseError("Incomplete DIS archive range")
                return start, total, etag, bytes(payload)
    except (TimeoutError, OSError) as exc:
        raise ApiUnavailable("DIS archive request failed") from exc


def _read_tables(total, ranges, names, network, since):
    with ZipFile(_ArchiveRanges(total, ranges)) as archive:
        with (
            archive.open(names[0]) as raw,
            io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream,
        ):
            samples = [
                row for row in csv.DictReader(stream)
                if row["cdreseau"] == network and date.fromisoformat(row["dateprel"]) >= since
            ]
        references = {row["referenceprel"] for row in samples}
        with (
            archive.open(names[1]) as raw,
            io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream,
        ):
            results = [row for row in csv.DictReader(stream) if row["referenceprel"] in references]
        return samples, results


async def read_department(
    session, url: str, year: int, department: str, network: str, since: date,
):
    """Return PLV and RESULT rows from the same public archive version."""
    host = urlsplit(url)
    if (
        host.scheme != "https"
        or host.netloc != "static.data.gouv.fr"
        or not host.path.endswith(f"/dis-{year}-dept.zip")
        or not re.fullmatch(r"(?:[0-9]{3}|02[AB])", department)
        or not re.fullmatch(r"[0-9]{9}", network)
    ):
        raise ValueError("Invalid departmental DIS source")
    offset, total, version, tail = await _get_range(session, url, f"-{_TAIL_BYTES}", _TAIL_BYTES)
    if offset != max(0, total - _TAIL_BYTES):
        raise ApiResponseError("DIS archive suffix did not match request")
    ranges = {offset: tail}
    names = tuple(f"DIS_{kind}_{year}_{department}.txt" for kind in ("PLV", "RESULT"))
    try:
        with ZipFile(_ArchiveRanges(total, ranges)) as archive:
            members: tuple[ZipInfo, ...] = tuple(archive.getinfo(name) for name in names)
        for member in members:
            if member.compress_size > _MAX_COMPRESSED or member.file_size > _MAX_UNCOMPRESSED:
                raise ApiResponseError("DIS department file exceeds size limit")
            start = member.header_offset
            length = min(total - start, member.compress_size + _MEMBER_OVERHEAD)
            actual, reported_total, _, payload = await _get_range(
                session, url, f"{start}-{start + length - 1}", length, version
            )
            if (actual, reported_total, len(payload)) != (start, total, length):
                raise ApiResponseError("DIS member range did not match request")
            ranges[start] = payload
        return await asyncio.to_thread(_read_tables, total, ranges, names, network, since)
    except (BadZipFile, KeyError, OSError, ValueError, csv.Error) as exc:
        raise ApiResponseError("Invalid or missing DIS department files") from exc
