"""Offline tests of the Hub'Eau Hydrometry adapter.

Real excerpts come from tests/fixtures/hydrometry (16 December 2026, public
stations); cases marked "synthetic" are built to cover degraded paths.
"""
import json
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from custom_components.hydrofrance.api.http import (
    ApiResponseError,
    ApiUnavailable,
    JsonClient,
    RateLimited,
)
from custom_components.hydrofrance.api.hydrometry import (
    HydrometryClient,
    normalize_station_code,
    parse_reading,
)
from custom_components.hydrofrance.models import (
    HydrometricObservation,
    HydrometricReading,
)
from custom_components.hydrofrance.polling import SharedPolling

FIXTURES = Path(__file__).parent / "fixtures" / "hydrometry"
NOW = datetime(2026, 12, 16, 12, 45, tzinfo=UTC)
TOURS = (47.394, 0.684)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["response"]


class Response:
    def __init__(self, status=200, data=None, headers=None):
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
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
    http = JsonClient(session, allowed_hosts=frozenset({"hubeau.eaufrance.fr"}), attempts=1)
    return HydrometryClient(http), session


def row(quantity, minutes_before, value, station="K490003010"):
    """Synthetic observation row with the observed field names."""
    return {
        "code_station": station, "code_site": station[:8], "grandeur_hydro": quantity,
        "date_obs": (NOW - timedelta(minutes=minutes_before)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "resultat_obs": value, "libelle_qualification_obs": "Non qualifiée",
        "libelle_statut": "Brute", "libelle_methode_obs": "Mesurée",
    }


def envelope(data, status=200):
    return Response(status, {"count": len(data), "next": None, "api_version": "2.0.1", "data": data})


class LatestTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_loire_height_and_flow_in_si_units(self):
        api, session = client(Response(206, fixture("observations_tr_loire_desc.json")))
        obs = await api.latest("K490003010", now=NOW)
        self.assertAlmostEqual(obs.height.value, 1.144)
        self.assertAlmostEqual(obs.flow.value, 196.0)
        self.assertEqual(obs.height.measured_at, datetime(2026, 12, 16, 12, tzinfo=UTC))
        self.assertEqual(obs.flow.method, "Calculée")
        self.assertEqual(obs.height.status, "Brute")
        self.assertEqual(obs.height.qualification, "Non qualifiée")
        # The fixture covers 10 minutes: no 24-hour reference, no invented change.
        self.assertIsNone(obs.height_24h)
        self.assertIsNone(obs.flow_24h)
        url, params = session.calls[0]
        self.assertEqual(url, "https://hubeau.eaufrance.fr/api/v2/hydrometrie/observations_tr")
        self.assertEqual(params["grandeur_hydro"], "H,Q")
        self.assertEqual(params["date_debut_obs"], "2026-12-15T10:45:00Z")
        self.assertEqual(params["sort"], "desc")
        self.assertLessEqual(params["size"], 1000)

    async def test_real_station_without_discharge(self):
        api, _ = client(Response(206, fixture("observations_tr_choisille_h_only.json")))
        obs = await api.latest("K493000201", now=NOW)
        self.assertAlmostEqual(obs.height.value, 0.308)
        self.assertIsNone(obs.flow)
        self.assertIsNone(obs.flow_24h)

    async def test_real_empty_response_is_not_an_observation(self):
        api, _ = client(Response(200, fixture("observations_tr_empty.json")))
        self.assertIsNone(await api.latest("K493000202", now=NOW))

    async def test_real_size_error_is_a_response_error(self):
        api, _ = client(Response(400, fixture("error_size_limit.json")))
        with self.assertRaises(ApiResponseError):
            await api.latest("K490003010", now=NOW)

    async def test_synthetic_24h_reference_and_negative_height(self):
        rows = [row("H", 5, -120.0), row("H", 24 * 60 + 20, -80.0), row("H", 26 * 60, -60.0),
                row("Q", 5, 1500.0)]
        api, _ = client(envelope(rows))
        obs = await api.latest("K490003010", now=NOW)
        self.assertAlmostEqual(obs.height.value, -0.12)
        self.assertAlmostEqual(obs.height_24h.value, -0.08)
        self.assertEqual(obs.height.measured_at - obs.height_24h.measured_at,
                         timedelta(hours=24, minutes=15))
        self.assertAlmostEqual(obs.flow.value, 1.5)
        self.assertIsNone(obs.flow_24h)

    async def test_synthetic_reference_outside_tolerance(self):
        api, _ = client(envelope([row("H", 5, 100.0), row("H", 23 * 60, 90.0)]))
        self.assertIsNone((await api.latest("K490003010", now=NOW)).height_24h)

    async def test_synthetic_order_is_not_trusted(self):
        api, _ = client(envelope([row("H", 30, 90.0), row("H", 5, 100.0)]))
        self.assertAlmostEqual((await api.latest("K490003010", now=NOW)).height.value, 0.1)

    async def test_synthetic_null_value_is_skipped_not_zero(self):
        api, _ = client(envelope([row("Q", 5, None), row("H", 5, 100.0)]))
        obs = await api.latest("K490003010", now=NOW)
        self.assertIsNone(obs.flow)
        api, _ = client(envelope([row("Q", 5, None)]))
        self.assertIsNone(await api.latest("K490003010", now=NOW))

    async def test_synthetic_other_station_and_conflicts_rejected(self):
        api, _ = client(envelope([row("H", 5, 100.0, station="K671091001")]))
        with self.assertRaises(ApiResponseError):
            await api.latest("K490003010", now=NOW)
        api, _ = client(envelope([row("H", 5, 100.0), row("H", 5, 101.0)]))
        with self.assertRaises(ApiResponseError):
            await api.latest("K490003010", now=NOW)

    async def test_synthetic_truncated_window_has_no_reference(self):
        rows = [row("H", 5, 100.0), row("H", 24 * 60 + 5, 90.0)]
        response = Response(206, {"count": 1500, "next": "<cursor>", "data": rows})
        api, _ = client(response)
        obs = await api.latest("K490003010", now=NOW)
        self.assertAlmostEqual(obs.height.value, 0.1)
        self.assertIsNone(obs.height_24h)

    async def test_window_is_computed_in_utc(self):
        from zoneinfo import ZoneInfo
        # 26 h before 29 March 2026 12:00 Paris (UTC+2), across the switch to DST.
        local = datetime(2026, 3, 29, 12, tzinfo=ZoneInfo("Europe/Paris"))
        api, session = client(envelope([]))
        await api.latest("K490003010", now=local)
        self.assertEqual(session.calls[0][1]["date_debut_obs"], "2026-03-28T08:00:00Z")

    async def test_synthetic_null_row_of_other_station_rejected(self):
        api, _ = client(envelope([row("H", 5, 100.0), row("Q", 5, None, station="K671091001")]))
        with self.assertRaises(ApiResponseError):
            await api.latest("K490003010", now=NOW)

    async def test_synthetic_duplicate_labels_resolved_in_any_order(self):
        raw = row("H", 5, 100.0)
        reviewed = {**raw, "libelle_statut": "Pré-validée"}
        for data in ([raw, reviewed], [reviewed, raw]):
            api, _ = client(envelope(data))
            obs = await api.latest("K490003010", now=NOW)
            self.assertEqual(obs.height.status, "Pré-validée")

    async def test_short_probe_window_has_no_reference(self):
        rows = [row("H", 5, 100.0), row("H", 24 * 60 + 5, 90.0)]
        api, session = client(envelope(rows))
        obs = await api.latest("K490003010", now=NOW, window=timedelta(hours=6), max_rows=4)
        self.assertIsNone(obs.height_24h)
        params = session.calls[0][1]
        self.assertEqual((params["date_debut_obs"], params["size"]), ("2026-12-16T06:45:00Z", 4))
        for window, size in ((timedelta(minutes=30), 4), (timedelta(hours=30), 4),
                             (timedelta(hours=6), 0), (timedelta(hours=6), 1001)):
            with self.assertRaises(ValueError):
                await api.latest("K490003010", now=NOW, window=window, max_rows=size)

    async def test_transport_errors_propagate(self):
        api, _ = client(Response(429, {}, {"Content-Type": "application/json", "Retry-After": "60"}))
        with self.assertRaises(RateLimited) as caught:
            await api.latest("K490003010", now=NOW)
        self.assertEqual(caught.exception.retry_after, 60)
        api, _ = client(Response(503, {}))
        with self.assertRaises(ApiUnavailable):
            await api.latest("K490003010", now=NOW)

    async def test_invalid_rows_rejected(self):
        for bad in ({**row("H", 5, 1.0), "date_obs": "2026-12-16T12:00:00"},
                    {**row("H", 5, 1.0), "grandeur_hydro": "X"},
                    {**row("H", 5, 1.0), "resultat_obs": "1"},
                    {**row("H", 5, 1.0), "resultat_obs": True}):
            with self.assertRaises(ApiResponseError):
                parse_reading(bad)


class StationTests(unittest.IsolatedAsyncioTestCase):
    def test_station_codes(self):
        self.assertEqual(normalize_station_code(" k490003010 "), "K490003010")
        for bad in ("K4900030", "K49000301O1", "", None):
            with self.assertRaises(ValueError):
                normalize_station_code(bad)

    async def test_real_station_reference(self):
        data = fixture("stations_tours_bbox.json")
        loire = next(r for r in data["data"] if r["code_station"] == "K490003010")
        api, session = client(envelope([loire]))
        station = await api.station_by_code("k490003010")
        self.assertEqual(station.name, "La Loire à Tours - Pont Mirabeau")
        self.assertEqual(station.river, "la Loire")
        self.assertEqual(station.commune_insee, "37261")
        self.assertTrue(station.in_service)
        self.assertEqual(session.calls[0][1]["code_station"], "K490003010")

    async def test_real_gauge_zero_altitude_and_its_absence(self):
        """#247: heights are relative to the gauge zero; its altitude when published."""
        data = fixture("stations_langeais.json")["data"]
        loire = next(r for r in data if r["code_station"] == "K683002001")
        roumer = next(r for r in data if r["code_station"] == "K681000201")
        api, _ = client(envelope([loire]))
        station = await api.station_by_code("K683002001")
        self.assertEqual(station.zero_altitude_m, 34.509)
        self.assertEqual(station.altitude_system_code, 3)
        api, _ = client(envelope([roumer]))
        station = await api.station_by_code("K681000201")
        self.assertIsNone(station.zero_altitude_m)
        self.assertIsNone(station.altitude_system_code)

    async def test_synthetic_invalid_altitude_stays_unknown(self):
        base = {"code_station": "K683002001", "code_site": "K6830020"}
        for altitude, code in ((True, 3), ("34.5", 3), (float("nan"), 3), (34.5, "3"), (34.5, -1)):
            api, _ = client(envelope([{**base, "altitude_ref_alti_station": altitude,
                                       "code_systeme_alti_site": code}]))
            station = await api.station_by_code("K683002001")
            if isinstance(altitude, float) and altitude == altitude:
                self.assertEqual(station.zero_altitude_m, 34.5)
                self.assertIsNone(station.altitude_system_code)
            else:
                self.assertIsNone(station.zero_altitude_m)
                self.assertIsNone(station.altitude_system_code)

    async def test_unknown_and_ambiguous_station(self):
        api, _ = client(envelope([]))
        self.assertIsNone(await api.station_by_code("Z999999999"))
        other = {"code_station": "K671091001", "code_site": "K6710910"}
        api, _ = client(envelope([other]))
        with self.assertRaises(ApiResponseError):
            await api.station_by_code("K490003010")

    async def test_real_discovery_excludes_closed_stations(self):
        api, session = client(Response(200, fixture("stations_tours_bbox.json")))
        stations = await api.discover(*TOURS)
        codes = [s.code_station for s in stations]
        self.assertNotIn("K490003101", codes)  # closed in 1977
        self.assertIn("K490003010", codes)
        self.assertEqual(stations, sorted(stations, key=lambda s: s.distance_km))
        self.assertEqual(session.calls[0][1]["en_service"], "true")
        api, _ = client(Response(200, fixture("stations_tours_bbox.json")))
        every = await api.discover(*TOURS, in_service_only=False)
        self.assertIn("K490003101", [s.code_station for s in every])

    async def test_discovery_bounds(self):
        api, _ = client()
        with self.assertRaises(ValueError):
            await api.discover(47.0, 0.7, radius_km=500)


class ObservationModelTests(unittest.TestCase):
    def test_freshness_uses_most_recent_quantity(self):
        old = HydrometricReading(1.0, NOW - timedelta(hours=10))
        recent = HydrometricReading(2.0, NOW - timedelta(hours=1))
        obs = HydrometricObservation("K490003010", NOW, old, recent)
        self.assertEqual(obs.measured_at, recent.measured_at)
        self.assertEqual(obs.freshness(NOW, timedelta(hours=2)), "fresh")
        self.assertEqual(obs.freshness(NOW, timedelta(minutes=30)), "stale")

    def test_requires_a_value(self):
        with self.assertRaises(ValueError):
            HydrometricObservation("K490003010", NOW, None, None)
        with self.assertRaises(ValueError):
            HydrometricReading(float("nan"), NOW)


class PollingIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_polling_with_station_code_identity(self):
        reading = HydrometricReading(1.0, NOW)

        async def fetch(code):
            return HydrometricObservation("K671091001", NOW, reading, None)

        polling = SharedPolling(fetch, identity=lambda obs: obs.code_station)
        try:
            self.assertEqual((await polling.get("K671091001")).status, "ok")
            self.assertEqual((await polling.get("K490003010")).status, "unavailable")
        finally:
            await polling.close()



class WeekReferenceTests(unittest.IsolatedAsyncioTestCase):
    """#247: the height closest to 7 days earlier, read in one small request."""

    TARGET = datetime(2026, 12, 17, tzinfo=UTC)

    async def test_real_window_gives_the_closest_height(self):
        api, session = client(Response(200, fixture("observations_tr_langeais_7d_window.json")))
        reference = await api.reference_at("K683002001", "H", self.TARGET)
        self.assertAlmostEqual(reference.value, -1.386)
        self.assertEqual(reference.measured_at, self.TARGET)
        url, params = session.calls[0]
        self.assertEqual(url, "https://hubeau.eaufrance.fr/api/v2/hydrometrie/observations_tr")
        self.assertEqual(params["grandeur_hydro"], "H")
        self.assertEqual(params["date_debut_obs"], "2026-12-16T23:30:00Z")
        self.assertEqual(params["date_fin_obs"], "2026-12-17T00:30:00Z")
        self.assertLessEqual(params["size"], 150)

    async def test_synthetic_outside_tolerance_or_empty_is_none(self):
        target = NOW - timedelta(days=7)
        api, _ = client(envelope([row("H", 7 * 24 * 60 + 31, -1393.0)]))
        self.assertIsNone(await api.reference_at("K490003010", "H", target))
        api, _ = client(envelope([]))
        self.assertIsNone(await api.reference_at("K490003010", "H", target))

    async def test_synthetic_truncated_window_is_none(self):
        target = NOW - timedelta(days=7)
        data = [row("H", 7 * 24 * 60, -1393.0)]
        # Either signal alone is enough: a next page, or a larger count.
        for payload in ({"count": 1, "next": "https://hubeau.eaufrance.fr/next", "data": data},
                        {"count": 400, "next": None, "data": data}):
            api, _ = client(Response(200, payload))
            self.assertIsNone(await api.reference_at("K490003010", "H", target))

    async def test_synthetic_same_instant_labels_and_conflicts(self):
        target = NOW - timedelta(days=7)
        raw = row("H", 7 * 24 * 60, -1393.0)
        reviewed = {**raw, "libelle_statut": "Pré-validée"}
        for rows_ in ([raw, reviewed], [reviewed, raw]):
            api, _ = client(envelope(rows_))
            self.assertEqual((await api.reference_at("K490003010", "H", target)).status, "Pré-validée")
        api, _ = client(envelope([raw, {**raw, "resultat_obs": -1390.0}]))
        with self.assertRaises(ApiResponseError):
            await api.reference_at("K490003010", "H", target)

    async def test_synthetic_other_station_and_quantity(self):
        target = NOW - timedelta(days=7)
        api, _ = client(envelope([row("H", 7 * 24 * 60, -1393.0, station="K671091001")]))
        with self.assertRaises(ApiResponseError):
            await api.reference_at("K490003010", "H", target)
        api, _ = client(envelope([row("Q", 7 * 24 * 60, 200000.0)]))
        self.assertIsNone(await api.reference_at("K490003010", "H", target))
        api, _ = client()
        with self.assertRaises(ValueError):
            await api.reference_at("K490003010", "X", target)
        with self.assertRaises(ValueError):
            await api.reference_at("K490003010", "H", target.replace(tzinfo=None))


if __name__ == "__main__":
    unittest.main()
