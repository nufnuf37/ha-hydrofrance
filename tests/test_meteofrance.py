"""Offline tests of the Météo-France adapter (#61, #63).

Synthetic answers written from the official OpenAPI document: no key was
available, so no real answer of this API has been recorded.
"""
import json
import unittest
from datetime import date

from custom_components.hydrofrance.api.http import (
    ApiResponseError,
    ApiUnavailable,
    JsonClient,
    RateLimited,
)
from custom_components.hydrofrance.api.meteofrance import (
    HOST,
    ApiKeyRefused,
    MeteoFranceClient,
    department_id,
    parse_daily_rain,
)

KEY = "synthetic-key-for-tests-only"
STATION = "01014002"
START, END = date(2026, 12, 20), date(2026, 12, 28)
CSV = "POSTE;DATE;RR;QRR;TN\n1014002;20261226;0,6;1;6,9\n1014002;20261227;;;\n1014002;20261228;12.4;1;3\n"


class Response:
    def __init__(self, status, body="", media="application/json", headers=None):
        self.status = status
        self.headers = {"Content-Type": media, **(headers or {})}
        self.raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.content = self

    async def iter_chunked(self, size):
        yield self.raw

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = iter(responses), []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return next(self.responses)


ORDER = Response(202, {"elaboreProduitAvecDemandeResponse": {"return": "2026012345678"}})


def client(*responses, key=KEY):
    session = Session(*responses)
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    http = JsonClient(session, allowed_hosts=frozenset({HOST}), attempts=1)
    return MeteoFranceClient(http, key, sleep=sleep), session, waits


def file(body=CSV):
    return Response(201, body, "text/csv")


class OrderTests(unittest.IsolatedAsyncioTestCase):
    async def test_order_wait_and_read(self):
        api, session, waits = client(ORDER, Response(204), Response(204), file())
        days = await api.daily_rain(STATION, START, END)
        self.assertEqual(days, {date(2026, 12, 26): 0.6, date(2026, 12, 28): 12.4})
        self.assertEqual(len(waits), 3)
        url, call = session.calls[0]
        self.assertTrue(url.endswith("/commande-station/quotidienne"))
        self.assertEqual(call["params"], {
            "id-station": STATION, "date-deb-periode": "2026-12-20T00:00:00Z",
            "date-fin-periode": "2026-12-28T23:59:59Z",
        })
        for url, call in session.calls:
            self.assertEqual(call["headers"]["apikey"], KEY)
            self.assertTrue(call["headers"]["User-Agent"].startswith("HydroFrance"))
            self.assertFalse(call["allow_redirects"])
            self.assertNotIn(KEY, url + str(call["params"]))

    async def test_each_failure_keeps_its_meaning_and_hides_the_key(self):
        cases = [
            (ApiKeyRefused, [Response(401)]), (ApiKeyRefused, [Response(403)]),
            (RateLimited, [Response(429, headers={"Retry-After": "60"})]),
            (ApiUnavailable, [Response(503)]), (ApiResponseError, [Response(400)]),
            (ApiResponseError, [Response(202, {})]), (ApiResponseError, [Response(202, [])]),
            (ApiResponseError, [Response(202, "not json")]),
            (ApiResponseError, [ORDER, Response(410)]), (ApiUnavailable, [ORDER, Response(500)]),
            (ApiResponseError, [ORDER, Response(201, "<html>", "text/html")]),
            (ApiUnavailable, [ORDER, *(Response(204) for _ in range(12))]),
        ]
        for expected, responses in cases:
            with self.subTest(expected=expected.__name__, last=responses[-1].status):
                api, _, _ = client(*responses)
                with self.assertRaises(expected) as caught:
                    await api.daily_rain(STATION, START, END)
                self.assertNotIn(KEY, str(caught.exception) + repr(caught.exception.__context__))

    async def test_period_and_station_are_checked_before_any_request(self):
        api, session, _ = client()
        for args in ((STATION, END, START), (STATION, date(2020, 1, 1), END), ("1014002", START, END)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                await api.daily_rain(*args)
        self.assertEqual(session.calls, [])

    async def test_day_outside_the_period_is_refused(self):
        api, _, _ = client(ORDER, file("POSTE;DATE;RR\n01014002;20250101;1\n"))
        with self.assertRaises(ApiResponseError):
            await api.daily_rain(STATION, START, END)

    def test_malformed_keys_are_refused(self):
        for key in ("", "short", "x" * 9000, "key with spaces inside", "good-looking-key\r\nHost: x"):
            with self.subTest(key=key[:20]), self.assertRaises(ValueError):
                client(key=key)


class ParserTests(unittest.TestCase):
    def test_hostile_files(self):
        for body in (b"", b"\xff\xfe", b"POSTE;DATE\n", b"POSTE;DATE;RR\n99999999;20261226;1\n",
                     b"POSTE;DATE;RR\n01014002;20261326;1\n", b"POSTE;DATE;RR\n01014002;2026;1\n",
                     b"POSTE;DATE;RR\n01014002;20261226;-1\n", b"POSTE;DATE;RR\n01014002;20261226;nan\n",
                     b"POSTE;DATE;RR\n01014002;20261226;wet\n"):
            with self.subTest(body=body), self.assertRaises(ApiResponseError):
                parse_daily_rain(body, STATION)
        self.assertEqual(parse_daily_rain(b"POSTE;DATE;RR\n", STATION), {})


class StationTests(unittest.IsolatedAsyncioTestCase):
    async def test_open_stations_nearest_first(self):
        def row(identity, lat, **extra):
            return {"id": identity, "nom": f"S{identity}", "posteOuvert": True, "lat": lat, "lon": 0.7, **extra}

        api, session, _ = client(Response(200, [
            row("37000002", 47.9), row("37000001", 47.4), row("37000003", 47.4, posteOuvert=False),
            row("37000004", None), row("bad", 47.4), "text",
        ]))
        stations = await api.rain_stations("37", 47.39, 0.68)
        self.assertEqual([s.station_id for s in stations], ["37000001", "37000002"])
        self.assertEqual(session.calls[0][1]["params"], {"id-departement": 37, "parametre": "precipitation"})

    def test_departments(self):
        self.assertEqual([department_id(code) for code in ("01", "2A", "2B", "974", "976")], [1, 20, 20, 974, 985])
        for code in ("", "2C", "1234"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                department_id(code)


if __name__ == "__main__":
    unittest.main()
