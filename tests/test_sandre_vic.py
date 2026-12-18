"""Offline tests of the Sandre WFS section traces (#58).

Real responses come from tests/fixtures/sandre_vic (17 December 2026, 10 km
boxes around the public centres of Tours and Aurillac from API Géo). Every
other payload is built here and marked "synthetic".
"""
import asyncio
import json
import unittest
from pathlib import Path

from custom_components.hydrofrance.api.http import ApiResponseError, JsonClient
from custom_components.hydrofrance.api.sandre_vic import (
    CRS,
    HOST,
    LAYER,
    OUTPUT_FORMAT,
    WFS_URL,
    SandreVicClient,
    parse_geometry,
    parse_traces,
)

FIXTURES = Path(__file__).parent / "fixtures" / "sandre_vic"


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))["response"]


class Response:
    def __init__(self, status=200, data=None, content_type="application/json; subtype=geojson", raw=None):
        self.status = status
        self.headers = {"Content-Type": content_type}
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
        self.calls.append((url, kwargs["params"]))
        return next(self.responses)


def client(*responses):
    session = Session(*responses)
    return SandreVicClient(JsonClient(session, allowed_hosts=frozenset({HOST}), attempts=1)), session


def feature(code="LC195", name="Loire tourangelle", geometry=None, kind="8"):
    # synthetic
    return {"type": "Feature", "properties": {"CdEntVigiCru": code, "LbEntVigiCru": name, "TypEntVigiCru": kind},
            "geometry": geometry if geometry is not None else {
                "type": "LineString", "coordinates": [[0.6, 47.3], [0.7, 47.4]]}}


def collection(*features, matched=None):
    # synthetic
    payload = {"type": "FeatureCollection", "features": list(features)}
    if matched is not None:
        payload["numberMatched"] = matched
    return payload


class RealResponses(unittest.TestCase):
    def test_tours_box_has_four_sections_with_traces(self):
        result = parse_traces(fixture("troncons_tours_bbox.json"))
        self.assertEqual(result.dropped, 0)
        self.assertEqual([s.code for s in result.sections], ["LC195", "LC295", "LC185", "LC285"])
        loire = result.sections[0]
        self.assertEqual(loire.name, "Loire tourangelle")
        self.assertEqual(len(loire.lines), 3)  # MultiLineString
        self.assertEqual(len(result.sections[1].lines), 1)  # LineString
        lon, lat = loire.lines[0][0]
        self.assertTrue(-5 < lon < 10 and 41 < lat < 52)  # longitude first, metropolitan France

    def test_aurillac_box_is_empty(self):
        result = parse_traces(fixture("troncons_aurillac_bbox.json"))
        self.assertEqual((result.sections, result.dropped), ((), 0))


class Parsing(unittest.TestCase):
    def test_rejects_non_collections(self):
        for payload in (None, [], {"type": "Feature"}, {"type": "FeatureCollection", "features": {}}):
            with self.assertRaises(ApiResponseError):
                parse_traces(payload)

    def test_rejects_truncated_page(self):
        with self.assertRaises(ApiResponseError):
            parse_traces(collection(feature(), matched=2))
        self.assertEqual(len(parse_traces(collection(feature(), matched=1)).sections), 1)
        # A non-integer count (WFS "unknown") is not checked.
        self.assertEqual(len(parse_traces(collection(feature(), matched="unknown")).sections), 1)

    def test_drops_unreadable_features(self):
        result = parse_traces(collection(
            feature(),
            feature(code="LC295", kind="7"),
            feature(code="bad code!"),
            feature(code=None),
            feature(code="LC296", name="  "),
            feature(code="LC297", geometry={"type": "Point", "coordinates": [0.6, 47.3]}),
            "not a feature",
        ))
        self.assertEqual([s.code for s in result.sections], ["LC195"])
        self.assertEqual(result.dropped, 6)

    def test_normalizes_codes_and_names(self):
        result = parse_traces(collection(feature(code=" lc195 ", name=" Loire ")))
        self.assertEqual((result.sections[0].code, result.sections[0].name), ("LC195", "Loire"))

    def test_duplicate_codes_are_ambiguous(self):
        result = parse_traces(collection(feature(), feature(), feature(code="LC295")))
        self.assertEqual([s.code for s in result.sections], ["LC295"])
        self.assertEqual(result.dropped, 2)

    def test_duplicate_with_unreadable_trace_is_still_ambiguous(self):
        broken = feature(geometry={"type": "LineString", "coordinates": []})
        for features in ((feature(), broken), (broken, feature())):
            result = parse_traces(collection(*features))
            self.assertEqual((result.sections, result.dropped), ((), 2))

    def test_geometry_validation(self):
        line = [[0.6, 47.3], [0.7, 47.4]]
        self.assertEqual(parse_geometry({"type": "MultiLineString", "coordinates": [line, line]}),
                         (((0.6, 47.3), (0.7, 47.4)),) * 2)
        self.assertEqual(parse_geometry({"type": "LineString", "coordinates": [[1, 2, 3], [1, 3]]}),
                         (((1.0, 2.0), (1.0, 3.0)),))
        for bad in (
            None, {}, {"type": "LineString", "coordinates": []},
            {"type": "MultiLineString", "coordinates": []},
            {"type": "MultiLineString", "coordinates": [line, []]},
            {"type": "LineString", "coordinates": [[0.6, 47.3]]},  # a lone vertex
            {"type": "LineString", "coordinates": [[0.6], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [[10 ** 400, 47.3], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [[True, 47.3], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [["0.6", 47.3], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [[float("nan"), 47.3], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [[181, 47.3], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": [[0.6, 91], [0.7, 47.4]]},
            {"type": "LineString", "coordinates": "0.6 47.3"},
        ):
            self.assertIsNone(parse_geometry(bad), bad)


class Client(unittest.TestCase):
    def run_async(self, coro):
        return asyncio.run(coro)

    def test_request_parameters(self):
        api, session = client(Response(data=fixture("troncons_tours_bbox.json")))
        result = self.run_async(api.sections_in_box(47.304368, 0.562051, 47.484232, 0.827749))
        self.assertEqual(len(result.sections), 4)
        url, params = session.calls[0]
        self.assertEqual(url, WFS_URL)
        self.assertEqual(params["TYPENAMES"], LAYER)
        self.assertEqual(params["OUTPUTFORMAT"], OUTPUT_FORMAT)
        self.assertEqual(params["SRSNAME"], CRS)
        # Latitude first with an EPSG URN, rounded outwards.
        self.assertEqual(params["BBOX"], f"47.30436,0.56205,47.48424,0.82775,{CRS}")

    def test_rejects_bad_boxes_before_any_request(self):
        api, session = client()
        for box in ((47.5, 0.5, 47.3, 0.8), (47.3, 0.8, 47.5, 0.5), (-91, 0, 0, 1), (40, 0, 43, 1),
                    (47.3, 0.5, 47.5, float("inf")), (47.3, "0.5", 47.5, 0.8)):
            with self.assertRaises(ValueError):
                self.run_async(api.sections_in_box(*box))
        self.assertEqual(session.calls, [])

    def test_xml_exception_report_is_an_error(self):
        # Live 17 Dec 2026: a refused output format answers HTTP 400 in XML.
        report = b'<?xml version="1.0"?><ows:ExceptionReport/>'
        api, _ = client(Response(400, raw=report, content_type="text/xml; charset=UTF-8"))
        with self.assertRaises(ApiResponseError):
            self.run_async(api.sections_in_box(47.3, 0.5, 47.5, 0.8))
        api, _ = client(Response(200, raw=report, content_type="text/xml; charset=UTF-8"))
        with self.assertRaises(ApiResponseError):
            self.run_async(api.sections_in_box(47.3, 0.5, 47.5, 0.8))


if __name__ == "__main__":
    unittest.main()
