"""Offline adapter and transport checks; synthetic responses."""
import asyncio
import json
import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.geo import (
    CommuneCentre,
    commune_by_code,
    commune_centres_at,
    communes_at,
    search_communes,
)
from custom_components.hydrofrance.api.http import (
    ApiResponseError,
    ApiUnavailable,
    JsonClient,
    RateLimited,
)
from custom_components.hydrofrance.api.piezometry import (
    PiezometryClient,
    parse_observation,
)
from custom_components.hydrofrance.api.user_agent import (
    MANIFEST,
    PROJECT_URL,
    USER_AGENT,
    build_user_agent,
)


class Response:
    def __init__(self, status=200, data=None, headers=None, raw=None):
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
        self.raw = raw if raw is not None else json.dumps(data).encode()
        self.content = self

    async def iter_chunked(self, size):
        yield self.raw

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class Session:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        result = next(self.responses)
        if isinstance(result, BaseException):
            raise result
        return result


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def client(self, session, **kwargs):
        return JsonClient(session, allowed_hosts=frozenset({"example.org"}), **kwargs)

    async def test_partial_json(self):
        session = Session(Response(206, {"data": []}))
        self.assertEqual(await self.client(session).get("https://example.org/data"), {"data": []})
        self.assertFalse(session.calls[0][1]["allow_redirects"])

    async def test_xml_content_type_and_size(self):
        xml = b"<ResultatLog/>"
        headers = {"Content-Type": "application/xml; charset=utf-8"}
        session = Session(Response(raw=xml, headers=headers))
        self.assertEqual(await self.client(session).get_xml("https://example.org"), xml)
        self.assertEqual(session.calls[0][1]["headers"],
                         {"Accept": "application/xml, text/xml", "User-Agent": USER_AGENT})
        self.assertFalse(session.calls[0][1]["allow_redirects"])
        with self.assertRaises(ApiResponseError):
            await self.client(Session(Response(raw=xml, headers=headers)), max_bytes=8).get_xml(
                "https://example.org"
            )
        with self.assertRaises(ApiResponseError):
            await self.client(Session(Response())).get_xml("https://example.org")

    async def test_user_agent_on_every_request(self):
        """#239: JSON and XML requests name HydroFrance, not the shared session."""
        xml = Response(raw=b"<a/>", headers={"Content-Type": "text/xml"})
        session = Session(Response(data={}), xml)
        client = self.client(session)
        await client.get("https://example.org/json")
        await client.get_xml("https://example.org/xml")
        self.assertEqual([call[1]["headers"]["User-Agent"] for call in session.calls],
                         [USER_AGENT, USER_AGENT])
        custom = Session(Response(data={}))
        await self.client(custom, user_agent="Test/1").get("https://example.org")
        self.assertEqual(custom.calls[0][1]["headers"]["User-Agent"], "Test/1")

    async def test_retry(self):
        sleep = AsyncMock()
        session = Session(Response(503), TimeoutError(), Response(200, []))
        self.assertEqual(await self.client(session, sleep=sleep).get("https://example.org"), [])
        self.assertEqual(sleep.await_count, 2)
        self.assertEqual([call[1]["headers"]["User-Agent"] for call in session.calls],
                         [USER_AGENT] * 3)

    async def test_rate_limit(self):
        session = Session(Response(429, headers={"Retry-After": "120"}))
        with self.assertRaises(RateLimited) as caught:
            await self.client(session).get("https://example.org")
        self.assertEqual(caught.exception.retry_after, 120)
        self.assertEqual(len(session.calls), 1)

    async def test_bad_responses(self):
        for response in (Response(302), Response(200, raw=b"not json"),
                         Response(200, headers={"Content-Type": "text/html"}),
                         Response(200, raw=b"123456789")):
            with self.subTest(status=response.status), self.assertRaises(ApiResponseError):
                await self.client(Session(response), max_bytes=8).get("https://example.org")

    async def test_unapproved_url(self):
        for url in ("http://example.org", "https://evil.example", "https://example.org:8080"):
            with self.assertRaises(ValueError):
                await self.client(Session()).get(url)

    async def test_failure_after_retries(self):
        with self.assertRaises(ApiUnavailable):
            await self.client(Session(Response(503)), attempts=1).get("https://example.org")

    async def test_cancellation(self):
        with self.assertRaises(asyncio.CancelledError):
            await self.client(Session(asyncio.CancelledError())).get("https://example.org")


def observation(station="BSS001FHPZ", date="2026-12-01T23:00:00Z", depth=60.595):
    return {"bss_id": station, "code_bss": "04578X0102/FAEP",
            "date_mesure": date, "profondeur_nappe": depth, "niveau_eau_ngf": None}


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_geo(self):
        http = AsyncMock()
        http.get.return_value = [{"code": "37261", "nom": "Tours"}]
        result = await communes_at(http, 47.394, 0.684)
        self.assertEqual(result[0].code, "37261")

    async def test_latest_and_empty(self):
        http = AsyncMock()
        http.get.return_value = {"data": [observation(), observation(date="2026-12-02T06:00:00Z", depth=15.197)]}
        client = PiezometryClient(http)
        self.assertEqual((await client.latest("BSS001FHPZ")).depth_m, 15.197)
        http.get.return_value = {"data": []}
        self.assertIsNone(await client.latest("BSS001FHPZ"))

    async def test_wrong_station(self):
        http = AsyncMock()
        http.get.return_value = {"data": [observation(station="other")]}
        with self.assertRaises(ApiResponseError):
            await PiezometryClient(http).latest("BSS001FHPZ")

    def test_bad_observations(self):
        for row in (observation(depth=True), observation(date="2026-12-01"), observation(depth=float("nan"))):
            with self.assertRaises(ApiResponseError):
                parse_observation(row, datetime.now(UTC))

    def test_depth_and_elevation_preserve_zero_null_and_utc(self):
        retrieved = datetime(2026, 12, 2, tzinfo=UTC)
        record = observation(date="2026-12-02T00:00:00+01:00", depth=0)
        record["niveau_eau_ngf"] = None
        parsed = parse_observation(record, retrieved)
        self.assertEqual(parsed.depth_m, 0.0)
        self.assertIsNone(parsed.elevation_ngf_m)
        self.assertEqual(parsed.measured_at, datetime(2026, 12, 1, 23, tzinfo=UTC))
        self.assertEqual(parsed.retrieved_at, retrieved)

        record["profondeur_nappe"] = "<0.01"
        with self.assertRaises(ApiResponseError):
            parse_observation(record, retrieved)

    async def test_discovery(self):
        http = AsyncMock()
        def station(identity, x, y):
            return {"bss_id": identity, "code_bss": identity + "/P",
                    "geometry": {"type": "Point", "coordinates": [x, y]},
                    "codes_bdlisa": ["123AE05"]}
        http.get.side_effect = [
            {"data": [station("near", 0.684, 47.394), station("far", 2, 48)], "next": "ignored"},
            {"data": [station("second", 0.7, 47.4)], "next": None},
        ]
        result = await PiezometryClient(http).discover(47.394, 0.684)
        self.assertEqual([s.bss_id for s in result], ["near", "second"])
        self.assertEqual(result[0].aquifer_codes, ("123AE05",))

    async def test_discovery_by_aquifer_checks_every_row(self):
        """Hub'Eau ignores unknown parameters: other aquifers may come back (#240)."""
        http = AsyncMock()

        def station(identity, codes):
            return {"bss_id": identity, "code_bss": identity + "/P", "codes_bdlisa": codes,
                    "geometry": {"type": "Point", "coordinates": [0.684, 47.394]}}

        http.get.return_value = {"next": None, "data": [
            station("exact", ["123AE05"]), station("several", ["121AB07", "123AE05"]),
            station("other", ["121AB07"]), station("parent", ["123AE"]), station("none", None),
        ]}
        result = await PiezometryClient(http).discover(47.394, 0.684, 50, bdlisa_code="123AE05")
        self.assertEqual([s.bss_id for s in result], ["exact", "several"])
        self.assertEqual(http.get.await_args.args[1]["code_bdlisa"], "123AE05")

        await PiezometryClient(http).discover(47.394, 0.684)
        self.assertNotIn("code_bdlisa", http.get.await_args.args[1])

    async def test_pagination_bound(self):
        http = AsyncMock()
        http.get.return_value = {"data": [], "next": "ignored"}
        with self.assertRaises(ApiResponseError):
            await PiezometryClient(http).discover(47.394, 0.684, max_pages=1)

    async def test_historical_code_fallback(self):
        http = AsyncMock()
        http.get.side_effect = [{"data": []}, {"data": [observation()]}]
        result = await PiezometryClient(http).latest("BSS001FHPZ", "04578X0102/FAEP")
        self.assertEqual(result.depth_m, 60.595)
        self.assertEqual(http.get.await_args_list[1].args[1]["code_bss"], "04578X0102/FAEP")


class CommuneSearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_postcode_preserves_zero_and_reads_longitude_first(self):
        http = AsyncMock()
        http.get.return_value = [{
            "nom": "Bourg-en-Bresse",
            "code": "01053",
            "codeDepartement": "01",
            "centre": {"type": "Point", "coordinates": [5.225, 46.205]},
        }]
        self.assertEqual(await search_communes(http, " 01000 "), [
            CommuneCentre("01053", "Bourg-en-Bresse", "01", 46.205, 5.225),
        ])
        self.assertEqual(http.get.await_args.args[1]["codePostal"], "01000")

    async def test_name_ignores_missing_or_invalid_centres(self):
        http = AsyncMock()
        http.get.return_value = [
            {"nom": "Tours", "code": "37261", "codeDepartement": "37", "centre": None},
            {
                "nom": "Tours", "code": "37261", "codeDepartement": "37",
                "centre": {"type": "Point", "coordinates": [False, 47.3943]},
            },
        ]
        self.assertEqual(await search_communes(http, "Tours"), [])
        self.assertEqual(http.get.await_args.args[1]["nom"], "Tours")

    async def test_rejects_incomplete_postcode_before_request(self):
        http = AsyncMock()
        with self.assertRaises(ValueError):
            await search_communes(http, "0100")
        http.get.assert_not_awaited()

    async def test_commune_by_code_reads_the_public_centre(self):
        # Live response of 17 December 2026, 10:17 UTC (public commune of Auch).
        http = AsyncMock()
        http.get.return_value = {
            "nom": "Auch", "code": "32013",
            "centre": {"type": "Point", "coordinates": [0.5673, 43.6602]}, "codeDepartement": "32",
        }
        self.assertEqual(await commune_by_code(http, "32013"),
                         CommuneCentre("32013", "Auch", "32", 43.6602, 0.5673))
        self.assertEqual(http.get.await_args.args[0], "https://geo.api.gouv.fr/communes/32013")

    async def test_commune_by_code_unknown_or_invalid(self):
        http = AsyncMock()
        http.get.side_effect = ApiResponseError("not found", status=404)  # synthetic
        self.assertIsNone(await commune_by_code(http, "99999"))
        http.get.side_effect = ApiResponseError("server", status=500)  # synthetic
        with self.assertRaises(ApiResponseError):
            await commune_by_code(http, "37261")
        http.get.side_effect = None
        http.get.return_value = {"nom": "Tours", "code": "37261", "codeDepartement": "37",  # synthetic
                                 "centre": {"type": "Point", "coordinates": [0.6949, 47.3943]}}
        with self.assertRaises(ApiResponseError):
            await commune_by_code(http, "32013")
        http.get.reset_mock()
        for invalid in ("3201", "ABCDE", "2C123"):
            with self.assertRaises(ValueError):
                await commune_by_code(http, invalid)
        http.get.assert_not_awaited()

    async def test_commune_centres_at_point(self):
        http = AsyncMock()
        http.get.return_value = [{"nom": "Auch", "code": "32013", "codeDepartement": "32",
                                  "centre": {"type": "Point", "coordinates": [0.5673, 43.6602]}}]
        self.assertEqual([c.code for c in await commune_centres_at(http, 43.6602, 0.5673)], ["32013"])
        self.assertEqual(http.get.await_args.args[1]["fields"], "nom,code,centre,codeDepartement")
        http.get.return_value = []  # at sea: a valid empty answer
        self.assertEqual(await commune_centres_at(http, 46, -4), [])
        http.get.return_value = {"oops": 1}  # synthetic
        with self.assertRaises(ApiResponseError):
            await commune_centres_at(http, 46, -4)
        with self.assertRaises(ValueError):
            await commune_centres_at(http, 91, 0)


class StationLookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_lookup_without_geometry(self):
        http = AsyncMock()
        http.get.return_value = {"data": [{
            "bss_id": "BSS001HMAP",
            "code_bss": "04862X0003/FAEP",
            "nom_commune": "Bourgueil",
            "codes_bdlisa": ["123AE05"],
        }]}
        station = await PiezometryClient(http).station_by_id("BSS001HMAP")
        self.assertEqual(station.code_bss, "04862X0003/FAEP")
        self.assertEqual(station.aquifer_codes, ("123AE05",))
        self.assertEqual(http.get.await_args.args[1]["bss_id"], "BSS001HMAP")

    async def test_missing_and_mismatched_station(self):
        http = AsyncMock()
        http.get.side_effect = [{"data": []}, {"data": [{"bss_id": "BSS999TEST"}]}]
        client = PiezometryClient(http)
        self.assertIsNone(await client.station_by_id("BSS001HMAP"))
        with self.assertRaises(ApiResponseError):
            await client.station_by_id("BSS001HMAP")


    async def test_optional_station_metadata_ignores_invalid_depth(self):
        http = AsyncMock()
        row = {
            "bss_id": "BSS999TEST",
            "code_bss": "BSS999TEST/X",
            "nom_commune": "Commune-Exemple",
            "code_commune_insee": "99018",
            "libelle_pe": "COMMUNE-EXEMPLE (99) PIEZO",
            "codes_bdlisa": ["121AB01"],
        }
        client = PiezometryClient(http)
        for raw_depth, expected in ((41.0, 41.0), (None, None), (-999, None), (True, None)):
            with self.subTest(depth=raw_depth):
                http.get.return_value = {"data": [{**row, "profondeur_investigation": raw_depth}]}
                metadata = await client.station_by_id("BSS999TEST")
                self.assertEqual(metadata.name, row["libelle_pe"])
                self.assertEqual(metadata.commune_insee, "99018")
                self.assertEqual(metadata.investigation_depth_m, expected)


class UserAgentTests(unittest.TestCase):
    def test_version_from_manifest(self):
        version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
        self.assertEqual(USER_AGENT, f"HydroFrance/{version} (+{PROJECT_URL})")
        self.assertEqual(PROJECT_URL, "https://github.com/nufnuf37/ha-hydrofrance")

    def test_unreadable_manifest_drops_version(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "manifest.json"
            fallback = f"HydroFrance (+{PROJECT_URL})"
            self.assertEqual(build_user_agent(missing), fallback)
            for content in ("{", "[]", "{}", "null", '{"version": 1}', '{"version": ""}',
                            '{"version": "1.0 x"}', '{"version": "1.0\\r\\nX: y"}',
                            '{"version": "1.\u00e9"}', '{"version": "localhost"}',
                            '{"version": "1.' + "1" * 80 + '"}', "[" * 100_000):
                missing.write_text(content, encoding="utf-8")
                self.assertEqual(build_user_agent(missing), fallback, content[:40])
            missing.write_bytes(b'{"version": "\xff"}')
            self.assertEqual(build_user_agent(missing), fallback)
            missing.write_text('{"version": "1.0.0b1"}', encoding="utf-8")
            self.assertEqual(build_user_agent(missing), f"HydroFrance/1.0.0b1 (+{PROJECT_URL})")
