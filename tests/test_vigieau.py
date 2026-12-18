"""Offline tests of the VigiEau adapter (#53).

Real excerpts come from tests/fixtures/vigieau (17 December 2026, public
communes and the public API Géo centre of Auch). Cases built in this file are
marked "synthetic" and cover degraded paths. Rule of #9: nothing unknown,
missing or failed may become an authorisation.
"""
import json
import unittest
from datetime import UTC, date, datetime
from pathlib import Path

from custom_components.hydrofrance.api.http import (
    ApiResponseError,
    ApiUnavailable,
    JsonClient,
    RateLimited,
)
from custom_components.hydrofrance.api.vigieau import (
    HOST,
    RestrictionStatus,
    VigiEauClient,
    evaluate,
    normalize_commune,
)

FIXTURES = Path(__file__).parent / "fixtures" / "vigieau"
NOW = datetime(2026, 12, 17, 0, 38, tzinfo=UTC)
RESTRICTED, NONE, UNKNOWN = (
    RestrictionStatus.RESTRICTED, RestrictionStatus.NO_RESTRICTION_CONFIRMED,
    RestrictionStatus.UNKNOWN,
)


def fixture(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data["status"], data["response"]


class Response:
    def __init__(self, status=200, data=None, headers=None):
        self.status = status
        self.headers = headers or {"Content-Type": "application/json; charset=utf-8"}
        self.raw = json.dumps(data).encode()
        self.content = self

    async def iter_chunked(self, size):
        yield self.raw

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


def real(name):
    return Response(*fixture(name))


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
    return VigiEauClient(http), session


def availability(status="available", as_of="2026-12-16T01:30:33.276Z"):
    """Synthetic availability block with the observed field names."""
    meta = {"status": status, "asOf": as_of, "sourceRevision": "169568", "officialUrl": None}
    return {"AEP": dict(meta), "SUP": dict(meta), "SOU": dict(meta)}


def zone(kind="AEP", severity="alerte", zone_id=1):
    """Synthetic zone with the observed field names."""
    return {
        "id": zone_id, "nom": "Zone", "code": None, "type": kind, "niveauGravite": severity,
        "departement": "35", "ressourceInfluencee": False, "usages": [],
        "arrete": {"id": 1, "dateDebutValidite": "2026-12-01T00:00:00.000Z",
                   "dateFinValidite": None, "cheminFichier": None,
                   "cheminFichierArreteCadre": None},
    }


class NominalTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmed_none_is_the_only_absence_of_restriction(self):
        api, session = client(real("zones_v2_tours_confirmed_none.json"))
        lookup = await api.restrictions(commune="37261", now=NOW)
        self.assertEqual(session.calls, [(f"https://{HOST}/api/zones/v2", {"commune": "37261"})])
        for kind in ("AEP", "SUP", "SOU"):
            result = lookup.for_type(kind)
            self.assertIs(result.status, NONE)
            self.assertIsNone(result.zone)
            self.assertEqual(result.source_revision, "169568")
        self.assertEqual(lookup.for_type("AEP").as_of,
                         datetime(2026, 12, 1, 1, 29, 29, 398000, tzinfo=UTC))

    async def test_real_zone_keeps_level_order_and_conditional_text(self):
        api, session = client(real("zones_v2_rennes_particulier.json"))
        lookup = await api.restrictions(commune="35238", profile="particulier", now=NOW)
        self.assertEqual(session.calls[0][1], {"commune": "35238", "profil": "particulier"})
        result = lookup.for_type("SUP")
        self.assertIs(result.status, RESTRICTED)
        self.assertEqual(result.reason, "alerte_renforcee")
        zone_ = result.zone
        self.assertEqual(zone_.code, "53_35_3")
        self.assertEqual(zone_.order.valid_from, date(2026, 12, 1))
        self.assertEqual(zone_.order.valid_until, date(2027, 1, 16))
        self.assertFalse(zone_.order.open_ended)
        self.assertTrue(zone_.uses_complete)
        self.assertTrue(zone_.order.document_url.startswith("https://"))
        texts = [use.description for use in zone_.uses]
        # Conditions and hours exist only as free text: kept verbatim.
        self.assertTrue(any(t.startswith("Interdit, sauf de 20 h à 8 h") for t in texts))
        self.assertTrue(all("particulier" in use.profiles for use in zone_.uses))
        self.assertIsNone(lookup.for_type("AEP").zone.code)

    async def test_point_query_with_one_type_unavailable(self):
        api, session = client(real("zones_v2_auch_centre_point.json"))
        lookup = await api.restrictions(latitude=43.6602, longitude=0.5673,
                                        profile="particulier", now=NOW)
        self.assertEqual(session.calls[0][1],
                         {"lat": 43.6602, "lon": 0.5673, "profil": "particulier"})
        self.assertEqual(lookup.for_type("AEP").reason, "crise")
        self.assertEqual(lookup.for_type("SUP").reason, "crise")
        sou = lookup.for_type("SOU")
        self.assertIs(sou.status, UNKNOWN)
        self.assertEqual(sou.reason, "unavailable")
        # A crisis zone may still list a use without limitation: the zone level
        # alone never decides a use (#56).
        texts = [u.description for u in lookup.for_type("AEP").zone.uses]
        self.assertIn("Pas de limitation sauf arrêté spécifique", texts)

    async def test_overseas_open_ended_order(self):
        api, _ = client(real("zones_v2_saint_denis_reunion.json"))
        lookup = await api.restrictions(commune="97411", profile="particulier", now=NOW)
        self.assertEqual(lookup.for_type("SOU").reason, "alerte")
        order = lookup.for_type("AEP").zone.order
        self.assertEqual(order.valid_from, date(2026, 11, 19))
        self.assertIsNone(order.valid_until)
        self.assertTrue(order.open_ended)

    async def test_selected_water_types_only(self):
        api, _ = client(real("zones_v2_auch_centre_point.json"))
        lookup = await api.restrictions(latitude=43.6602, longitude=0.5673,
                                        water_types=("SOU",), now=NOW)
        self.assertEqual([r.water_type for r in lookup.results], ["SOU"])
        with self.assertRaises(KeyError):
            lookup.for_type("AEP")


class DegradedTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_commune_is_unknown_not_unrestricted(self):
        api, _ = client(real("zones_v2_unknown_commune.json"))
        lookup = await api.restrictions(commune="99999", now=NOW)
        self.assertTrue(all(r.status is UNKNOWN and r.reason == "unavailable"
                            for r in lookup.results))

    async def test_ambiguous_commune_409_is_unknown_for_every_type(self):
        api, _ = client(real("zones_v2_auch_commune_409.json"))
        lookup = await api.restrictions(commune="32013", profile="particulier", now=NOW)
        self.assertEqual({(r.status, r.reason) for r in lookup.results},
                         {(UNKNOWN, "ambiguous_location")})
        self.assertEqual(lookup.retrieved_at, NOW)

    async def test_http_error_carries_status(self):
        api, _ = client(Response(404, {"statusCode": 404}))
        with self.assertRaises(ApiResponseError) as caught:
            await api.restrictions(commune="37261", now=NOW)
        self.assertEqual(caught.exception.status, 404)
        self.assertIsNone(ApiResponseError("schema").status)

    async def test_http_errors_raise_instead_of_answering(self):
        cases = [
            (Response(400, {"statusCode": 400}), ApiResponseError),
            (Response(404, {"statusCode": 404}), ApiResponseError),
            (Response(410, {"statusCode": 410}), ApiResponseError),
            (Response(503, {}), ApiUnavailable),
            (Response(429, {}, {"Retry-After": "1", "Content-Type": "application/json"}),
             RateLimited),
            (Response(200, None, {"Content-Type": "text/html"}), ApiResponseError),
        ]
        for response, error in cases:
            api, _ = client(response)
            with self.subTest(status=response.status), self.assertRaises(error):
                await api.restrictions(commune="37261", now=NOW)

    async def test_invalid_inputs_are_refused_before_any_request(self):
        api, session = client()
        bad = [
            {"commune": "3726"}, {"commune": "37261", "profile": "foo"},
            {"commune": "37261", "water_types": ("XXX",)}, {"commune": "37261", "water_types": ()},
            {"latitude": 91.0, "longitude": 0.0}, {"latitude": float("nan"), "longitude": 0.0},
            {"latitude": 47.0}, {}, {"latitude": True, "longitude": 0.0}, {"commune": "37261", "latitude": 1.0, "longitude": 1.0},
        ]
        for kwargs in bad:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                await api.restrictions(**kwargs)
        with self.assertRaises(ValueError):
            await api.restrictions(commune="37261", now=NOW.replace(tzinfo=None))
        self.assertEqual(session.calls, [])
        self.assertEqual(normalize_commune(" 2a004 "), "2A004")


class EvaluateTests(unittest.TestCase):
    """Synthetic payloads for contradictions the live API did not show."""

    def check(self, payload, reason, kind="AEP"):
        result = evaluate(payload, kind, NOW)
        self.assertIs(result.status, UNKNOWN)
        self.assertEqual(result.reason, reason)
        self.assertIsNone(result.zone)

    def test_synthetic_contradictions_are_unknown(self):
        self.check({"zones": [zone()], "availability": availability("confirmed_none")},
                   "inconsistent_availability")
        self.check({"zones": [], "availability": availability("confirmed_none", None)},
                   "confirmation_undated")
        self.check({"zones": [], "availability": availability()}, "available_without_zone")
        self.check({"zones": [zone(zone_id=1), zone(zone_id=2)], "availability": availability()},
                   "multiple_zones")
        self.check({"zones": [zone(severity="rouge")], "availability": availability()},
                   "invalid_zone")
        self.check({"zones": [], "availability": availability("pending")}, "unknown_status")
        self.check({"zones": [], "availability": {}}, "availability_missing")
        self.check({"zones": []}, "availability_missing")
        for stray in (None, "x", {"type": None}, {"type": "XXX"}, {}):
            with self.subTest(stray=stray):
                self.check({"zones": [stray], "availability": availability("confirmed_none")},
                           "unclassified_zone")
        future = availability("confirmed_none", "2099-01-01T00:00:00.000Z")
        self.check({"zones": [], "availability": future}, "confirmation_in_future")
        unrevised = availability("confirmed_none")
        unrevised["AEP"]["sourceRevision"] = None
        self.check({"zones": [], "availability": unrevised}, "confirmation_undated")
        self.check({"zones": [zone(zone_id=True)], "availability": availability()}, "invalid_zone")
        for text in ("2026-12-16X01:30:33Z", "2026-12-16 01:30:33Z", "0001-01-01T00:00:00+01:00"):
            with self.subTest(as_of=text):
                self.check({"zones": [], "availability": availability("confirmed_none", text)},
                           "confirmation_undated")

    def test_synthetic_small_clock_skew_is_tolerated(self):
        meta = availability("confirmed_none", "2026-12-17T00:45:00Z")
        self.assertIs(evaluate({"zones": [], "availability": meta}, "AEP", NOW).status, NONE)

    def test_synthetic_other_type_zone_does_not_leak(self):
        payload = {"zones": [zone("SUP", "crise")], "availability": availability()}
        self.assertIs(evaluate(payload, "SUP", NOW).status, RESTRICTED)
        self.check(payload, "available_without_zone", "AEP")

    def test_synthetic_malformed_payload_raises(self):
        for payload in (None, [], {"zones": None}):
            with self.subTest(payload=payload), self.assertRaises(ApiResponseError):
                evaluate(payload, "AEP", NOW)

    def test_synthetic_unsafe_order_links_are_dropped(self):
        row = zone()
        row["arrete"] = {"id": "x", "cheminFichier": "javascript:alert(1)",
                         "cheminFichierArreteCadre": "https://regleau.s3.gra.perf.cloud.ovh.net/cadre.pdf"}
        result = evaluate({"zones": [row], "availability": availability()}, "AEP", NOW)
        self.assertIs(result.status, RESTRICTED)
        self.assertIsNone(result.zone.order.document_url)
        self.assertEqual(result.zone.order.framework_url, "https://regleau.s3.gra.perf.cloud.ovh.net/cadre.pdf")

    def test_synthetic_missing_optional_fields(self):
        row = zone()
        row.update(arrete=None, usages=None, ressourceInfluencee=None)
        result = evaluate({"zones": [row], "availability": availability()}, "AEP", NOW)
        self.assertIs(result.status, RESTRICTED)
        self.assertIsNone(result.zone.order)
        self.assertEqual(result.zone.uses, ())
        self.assertFalse(result.zone.uses_complete)
        self.assertIsNone(result.zone.influenced_resource)
        row["arrete"] = {"id": "x", "dateDebutValidite": "bad", "dateFinValidite": 5}
        row["usages"] = [{"nom": ""}, "x", {"nom": "Usage", "id": 3, "concerneParticulier": True}]
        result = evaluate({"zones": [row], "availability": availability("available", "bad")}, "AEP", NOW)
        self.assertEqual((result.zone.order.order_id, result.zone.order.valid_from), (None, None))
        self.assertEqual([u.name for u in result.zone.uses], ["Usage"])
        self.assertFalse(result.zone.uses_complete)
        self.assertFalse(result.zone.order.open_ended)
        self.assertEqual(result.zone.uses[0].profiles, frozenset({"particulier"}))
        self.assertIsNone(result.as_of)
        for text in ("2026-12-01garbage", "2026-12-01T12:00:00Z", "2026-13-01"):
            row["arrete"]["dateDebutValidite"] = text
            result = evaluate({"zones": [row], "availability": availability()}, "AEP", NOW)
            self.assertIsNone(result.zone.order.valid_from, text)
        row["arrete"] = {"dateDebutValidite": "2026-12-01", "dateFinValidite": "bad"}
        order = evaluate({"zones": [row], "availability": availability()}, "AEP", NOW).zone.order
        self.assertEqual((order.valid_from, order.valid_until, order.open_ended),
                         (date(2026, 12, 1), None, False))
        naive = {"zones": [row], "availability": availability("available", "2026-12-16T01:30:33")}
        self.assertIsNone(evaluate(naive, "AEP", NOW).as_of)


if __name__ == "__main__":
    unittest.main()
