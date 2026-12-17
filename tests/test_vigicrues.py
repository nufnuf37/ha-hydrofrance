"""Offline tests of the Vigicrues adapter (#57).

Real excerpts come from tests/fixtures/vigicrues (17 December 2026, public
sections and the public station K490003010, the Loire at Tours). On that day
every section was green: yellow, orange and red cases are built in this file
and marked "synthetic". Rule of #9: a missing or unreadable level is unknown,
never green.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from custom_components.hydrofrance.api.http import (
    ApiResponseError, ApiUnavailable, JsonClient, RateLimited,
)
from custom_components.hydrofrance.api.vigicrues import (
    FORECAST_URL, HOST, TRONCONS_URL, VIGILANCE_URL, VigicruesClient, VigilanceLevel,
    normalize_section_code, parse_bulletin, parse_forecast,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigicrues"
NOW = datetime(2026, 12, 17, 0, 45, tzinfo=timezone.utc)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["response"]


class Response:
    def __init__(self, status=200, data=None, headers=None):
        self.status = status
        self.headers = headers or {"Content-Type": "application/json;charset=UTF-8"}
        self.raw = json.dumps(data).encode()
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
        self.calls.append((url, kwargs["params"]))
        return next(self.responses)


def client(*responses):
    session = Session(*responses)
    http = JsonClient(session, allowed_hosts=frozenset({HOST}), attempts=1)
    return VigicruesClient(http), session


def bulletin(*levels, published="2026-12-16T14:55:45+00:00"):
    """Synthetic bulletin with the observed field names; levels are (code, value)."""
    return {
        "type": "FeatureCollection", "name": "InfoVigiCru", "RefInfoVigiCru": "17122026_10",
        "DtHrInfoVigiCru": published,
        "features": [{"type": "Feature", "geometry": None, "properties": {
            "CdEntCru": code, "TypEntCru": "8", "LbEntCru": code, "NivInfViCr": value,
        }} for code, value in levels],
    }


class VigilanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_green_bulletin(self):
        api, session = client(Response(200, fixture("info_vigicru_excerpt.json")))
        result = await api.vigilance(now=NOW)
        self.assertEqual(session.calls, [(VIGILANCE_URL, None)])
        self.assertEqual(result.reference, "16122026_16")
        self.assertEqual(result.published_at, datetime(2026, 12, 16, 14, 55, 45, tzinfo=timezone.utc))
        section = result.for_section("lc195")
        self.assertEqual((section.code, section.level, section.reason),
                         ("LC195", VigilanceLevel.GREEN, "official"))
        self.assertEqual(result.names["LC195"], "Loire tourangelle")

    async def test_section_absent_from_bulletin_is_unknown_not_green(self):
        api, _ = client(Response(200, fixture("info_vigicru_excerpt.json")))
        result = await api.vigilance(now=NOW)
        # GU1 is in the reference list but not in the bulletin (real, 17/12).
        listed = fixture("troncons_list_excerpt.json")["ListEntVigiCru"]
        self.assertIn("GU1", [row["CdEntVigiCru"] for row in listed])
        section = result.for_section("GU1")
        self.assertIsNone(section.level)
        self.assertEqual(section.reason, "not_covered")

    def test_synthetic_yellow_orange_red(self):
        result = parse_bulletin(bulletin(("A1", 2), ("B2", 3), ("C3", 4), ("D4", 1)), NOW)
        self.assertEqual([result.for_section(c).level for c in ("A1", "B2", "C3", "D4")],
                         [VigilanceLevel.YELLOW, VigilanceLevel.ORANGE, VigilanceLevel.RED,
                          VigilanceLevel.GREEN])

    def test_synthetic_unreadable_levels_are_unknown(self):
        result = parse_bulletin(bulletin(
            ("A1", 0), ("B2", 5), ("C3", None), ("D4", "2"), ("E5", True), ("F6", 2), ("F6", 3),
            ("G7", 2), ("G7", 2)), NOW)
        for code in ("A1", "B2", "C3", "D4", "E5", "F6"):
            with self.subTest(code=code):
                self.assertEqual((result.for_section(code).level, result.for_section(code).reason),
                                 (None, "invalid_level"))
        self.assertEqual(result.for_section("G7").level, VigilanceLevel.YELLOW)

    def test_synthetic_contradictions_in_any_order_or_case(self):
        cases = [(("LC195", 1), ("lc195", 4)), (("A1", 1), ("A1", None)), (("A1", None), ("A1", 1)),
                 (("A1", 1.0),), (("A1", "1"),)]
        for levels in cases:
            result = parse_bulletin(bulletin(*levels), NOW)
            code = levels[0][0]
            with self.subTest(levels=levels):
                self.assertEqual((result.for_section(code).level, result.for_section(code).reason),
                                 (None, "invalid_level"))
                self.assertNotIn(code.upper(), result.covered)
        payload = bulletin(("A1", 2))
        del payload["features"][0]["properties"]["NivInfViCr"]
        self.assertEqual(parse_bulletin(payload, NOW).for_section("A1").reason, "invalid_level")

    def test_synthetic_malformed_dates_are_undated(self):
        for published in ("2026-12-16X14:55:45+00:00", "2026-12-16 14:55:45+00:00",
                          "0001-01-01T00:00:00+01:00", "2026-12-16T14:55:45", 1797467745000):
            result = parse_bulletin(bulletin(("A1", 1), published=published), NOW)
            with self.subTest(published=published):
                self.assertEqual(result.for_section("A1").reason, "bulletin_undated")
        self.assertEqual(parse_bulletin(bulletin(("A1", 1), published="2026-12-17T00:54:59Z"),
                                        NOW).for_section("A1").reason, "official")
        with self.assertRaises(ValueError):
            parse_bulletin(bulletin(("A1", 1)), NOW.replace(tzinfo=None))

    def test_synthetic_undated_or_future_bulletin_is_unknown(self):
        for published, reason in ((None, "bulletin_undated"), ("2026-12-16T15:55:45", "bulletin_undated"),
                                  ("2099-01-01T00:00:00+00:00", "bulletin_in_future")):
            result = parse_bulletin(bulletin(("A1", 3), published=published), NOW)
            with self.subTest(published=published):
                self.assertEqual((result.for_section("A1").level, result.for_section("A1").reason),
                                 (None, reason))

    def test_synthetic_other_entities_and_malformed_features_are_ignored(self):
        payload = bulletin(("A1", 4))
        payload["features"] += [None, {"properties": None},
                                {"properties": {"CdEntCru": "30", "TypEntCru": "5", "NivInfViCr": 4}},
                                {"properties": {"CdEntCru": None, "TypEntCru": "8", "NivInfViCr": 4}}]
        result = parse_bulletin(payload, NOW)
        self.assertEqual(result.covered, frozenset({"A1"}))
        self.assertEqual(result.for_section("30").reason, "not_covered")

    def test_malformed_payloads_raise(self):
        for payload in (None, [], {"features": None},
                        [{"error_msg": "Problème", "code": 400}]):
            with self.subTest(payload=payload), self.assertRaises(ApiResponseError):
                parse_bulletin(payload, NOW)
        with self.assertRaises(ValueError):
            normalize_section_code("lc-195")

    async def test_transport_failures_raise(self):
        for response, error in (
            (Response(503, {}), ApiUnavailable),
            (Response(429, {}, {"Retry-After": "60", "Content-Type": "application/json"}), RateLimited),
            (Response(302, None, {"Content-Type": "text/html"}), ApiResponseError),
        ):
            api, _ = client(response)
            with self.subTest(status=response.status), self.assertRaises(error):
                await api.vigilance(now=NOW)


class SectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_reference_list(self):
        api, session = client(Response(200, fixture("troncons_list_excerpt.json")))
        sections = await api.sections()
        self.assertEqual(session.calls, [(TRONCONS_URL, None)])
        self.assertEqual(sections["LC195"], "Loire tourangelle")
        self.assertEqual(set(sections), {"AD1", "GU1", "LC195"})

    async def test_synthetic_ambiguous_or_empty_reference_list(self):
        # synthetic: a code listed twice with two names is left out (#58).
        rows = [{"CdEntVigiCru": "LC195", "TypEntVigiCru": "8", "LbEntVigiCru": "Loire tourangelle"},
                {"CdEntVigiCru": "lc195", "TypEntVigiCru": "8", "LbEntVigiCru": "Autre nom"},
                {"CdEntVigiCru": "AD1", "TypEntVigiCru": "8", "LbEntVigiCru": "Adour amont - Echez"},
                {"CdEntVigiCru": "AD1", "TypEntVigiCru": "8", "LbEntVigiCru": "Adour amont - Echez"}]
        api, _ = client(Response(200, {"ListEntVigiCru": rows}))
        self.assertEqual(await api.sections(), {"AD1": "Adour amont - Echez"})
        # An empty list would make every section unknown: it is an error.
        for rows in ([], [{"CdEntVigiCru": "K490003010", "TypEntVigiCru": "7", "LbEntVigiCru": "Tours"}]):
            api, _ = client(Response(200, {"ListEntVigiCru": rows}))
            with self.subTest(rows=rows), self.assertRaises(ApiResponseError):
                await api.sections()

    async def test_real_section_detail(self):
        api, session = client(Response(200, fixture("troncon_lc195.json")))
        section = await api.section("LC195")
        self.assertEqual(session.calls[0][1], {"CdEntVigiCru": "LC195", "TypEntVigiCru": "8"})
        self.assertEqual((section.name, section.territory), ("Loire tourangelle", "30"))
        codes = [station.code for station in section.stations]
        self.assertIn("K490003010", codes)
        self.assertEqual(len(codes), 4)

    async def test_unknown_section_error_body_raises(self):
        api, _ = client(Response(200, fixture("troncon_unknown.json")))
        with self.assertRaises(ApiResponseError):
            await api.section("ZZ9")

    async def test_synthetic_detail_of_another_entity_raises(self):
        payload = fixture("troncon_lc195.json")
        api, _ = client(Response(200, payload))
        with self.assertRaises(ApiResponseError):
            await api.section("AD1")
        api, _ = client(Response(200, {"ListEntVigiCru": None}))
        with self.assertRaises(ApiResponseError):
            await api.section("LC195")


class ForecastTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_height_forecast_is_distinct_from_observations(self):
        api, session = client(Response(200, fixture("prevision_k490003010_H.json")))
        forecast = await api.forecast("K490003010")
        self.assertEqual(session.calls, [(FORECAST_URL, {
            "CdEntVigiCru": "K490003010", "TypEntVigiCru": "7", "FormatDate": "iso"})])
        self.assertEqual((forecast.quantity, forecast.dropped, len(forecast.points)), ("H", 0, 4))
        self.assertEqual(forecast.produced_at, datetime(2026, 12, 16, 9, 13, 37, tzinfo=timezone.utc))
        first = forecast.points[0]
        self.assertEqual(first.at, datetime(2026, 12, 17, 1, 0, tzinfo=timezone.utc))
        self.assertEqual((first.low, first.central, first.high), (1.13, 1.18, 1.22))
        self.assertIn("9 chances sur 10", forecast.comment)

    async def test_real_discharge_forecast(self):
        api, session = client(Response(200, fixture("prevision_k490003010_Q.json")))
        forecast = await api.forecast("K490003010", "Q")
        self.assertEqual(session.calls[0][1]["GrdSimul"], "Q")
        self.assertEqual(forecast.points[0].central, 204.86)

    async def test_station_without_forecast_returns_none(self):
        api, _ = client(Response(200, fixture("prevision_no_forecast.json")))
        self.assertIsNone(await api.forecast("K493000201"))

    async def test_invalid_requests_are_refused(self):
        api, session = client()
        for args in (("K49",), ("K490003010", "X")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                await api.forecast(*args)
        self.assertEqual(session.calls, [])

    def test_synthetic_degraded_points_are_dropped(self):
        payload = fixture("prevision_k490003010_H.json")
        payload["Simul"]["Prevs"] = [
            {"DtPrev": "2026-12-17T05:00:00+01:00", "ResMinPrev": 1.1, "ResMoyPrev": 1.2, "ResMaxPrev": 1.3},
            {"DtPrev": "2026-12-17T03:00:00+01:00", "ResMoyPrev": 1.2},
            {"DtPrev": "2026-12-17T04:00:00", "ResMoyPrev": 1.2},
            {"DtPrev": 1797469200000, "ResMoyPrev": 1.2},
            {"DtPrev": "2026-12-17T06:00:00+01:00", "ResMinPrev": 1.3, "ResMoyPrev": 1.2},
            {"DtPrev": "2026-12-17T07:00:00+01:00", "ResMoyPrev": None},
            {"DtPrev": "2026-12-17T08:00:00+01:00", "ResMoyPrev": float("nan")},
            {"DtPrev": "2026-12-17T09:00:00+01:00", "ResMoyPrev": 10 ** 400},
            {"DtPrev": "2026-12-17T10:00:00+01:00", "ResMinPrev": True, "ResMoyPrev": 1.2},
            {"DtPrev": "2026-12-17T11:00:00+01:00", "ResMoyPrev": 1.2, "ResMaxPrev": "1.3"},
            "x",
        ]
        forecast = parse_forecast(payload, "K490003010", "H")
        self.assertEqual([p.at.hour for p in forecast.points], [2, 4])
        self.assertEqual(forecast.points[0].low, None)
        self.assertEqual(forecast.dropped, 9)

    def test_synthetic_mismatch_and_malformed_raise(self):
        payload = fixture("prevision_k490003010_H.json")
        other_type = json.loads(json.dumps(payload))
        other_type["Simul"]["TypEntVigiCru"] = "8"
        with self.assertRaises(ApiResponseError):
            parse_forecast(other_type, "K490003010", "H")
        for station, quantity in (("K493000201", "H"), ("K490003010", "Q")):
            with self.subTest(station=station, quantity=quantity), \
                    self.assertRaises(ApiResponseError):
                parse_forecast(payload, station, quantity)
        for bad in (None, {"Simul": None}, {"Simul": {"Prevs": None}},
                    {"Simul": {"Prevs": []}, "code": 500},
                    {"Simul": {"Prevs": [], "CdEntVigiCru": "K493000201"}, "code": 204}):
            with self.subTest(bad=bad), self.assertRaises(ApiResponseError):
                parse_forecast(bad, "K490003010", "H")


if __name__ == "__main__":
    unittest.main()
