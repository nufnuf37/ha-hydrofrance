import io
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from custom_components.hydrofrance.api.dis_archive import read_department
from custom_components.hydrofrance.api.http import ApiResponseError, RateLimited

_URL = "https://static.data.gouv.fr/dis-2026-dept.zip"


class ArchiveResponse:
    def __init__(self, data, requested, status, etag):
        bounds = requested.removeprefix("bytes=")
        if bounds.startswith("-"):
            start, end = max(0, len(data) - int(bounds[1:])), len(data) - 1
        else:
            start, end = map(int, bounds.split("-"))
        self.payload = data[start:end + 1]
        self.content = self
        self.status = status
        self.headers = {
            "ETag": etag,
            "Content-Range": f"bytes {start}-{end}/{len(data)}",
            "Retry-After": "30",
        }

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def iter_chunked(self, count):
        for offset in range(0, len(self.payload), count):
            yield self.payload[offset:offset + count]


class ArchiveSession:
    def __init__(self, data, status=206, change_version=False):
        self.data = data
        self.status = status
        self.change_version = change_version
        self.requests = []

    def get(self, url, *, headers, allow_redirects):
        self.requests.append(headers)
        etag = '"changed"' if self.change_version and len(self.requests) > 1 else '"original"'
        return ArchiveResponse(self.data, headers["Range"], self.status, etag)


class TestDisArchive(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = Path(__file__).parent / "fixtures" / "sise_eaux"
        stream = io.BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.write(root / "quality_plv.csv", "DIS_PLV_2026_075.txt")
            archive.writestr("other_department.txt", b" " * 400_000)
            archive.write(root / "quality_result.csv", "DIS_RESULT_2026_075.txt")
        self.data = stream.getvalue()

    async def read(self, session):
        return await read_department(session, _URL, 2026, "075", "075000221", date(2026, 6, 1))

    async def test_reads_ranges_and_filters_before_join(self):
        session = ArchiveSession(self.data)
        samples, results = await self.read(session)
        self.assertEqual([row["referenceprel"] for row in samples], ["07500217109"])
        self.assertEqual(len(results), 5)
        self.assertEqual(len(session.requests), 3)
        self.assertEqual(session.requests[1]["If-Match"], '"original"')

    async def test_rejects_full_response_and_changed_version(self):
        for session in (ArchiveSession(self.data, status=200),
                        ArchiveSession(self.data, change_version=True)):
            with self.assertRaises(ApiResponseError):
                await self.read(session)

    async def test_propagates_retry_after(self):
        with self.assertRaises(RateLimited) as error:
            await self.read(ArchiveSession(self.data, status=429))
        self.assertEqual(error.exception.retry_after, 30)
