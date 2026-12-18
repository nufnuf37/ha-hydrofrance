"""Contract tests for the BDLISA XML subset."""
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.bdlisa import (
    MAX_LOG_BYTES,
    WPS_URL,
    BdlisaLog,
    fetch_bdlisa_log,
    parse_bdlisa_log,
)
from custom_components.hydrofrance.api.http import ApiResponseError

HEADER = b"<ResultatLog><Donnee><Version>3</Version></Donnee>"
FOOTER = b"<StructureLog/></ResultatLog>"


class BdlisaLogTests(TestCase):
    def test_extracts_local_codes_from_tours_excerpt(self):
        entities = b"""<ListeEntites>
          <Entite><Code>121</Code><Niveau id="1">Nationale</Niveau></Entite>
          <Entite><Code>121AB</Code><Niveau id="2">Regionale</Niveau></Entite>
          <Entite><Code>121AB05</Code><Niveau id="3">Locale</Niveau></Entite>
          <Entite><Code>123AE05</Code><Niveau id="3">Locale</Niveau></Entite>
        </ListeEntites>"""
        self.assertEqual(
            parse_bdlisa_log(HEADER + entities + FOOTER),
            BdlisaLog("3", frozenset({"121AB05", "123AE05"})),
        )

    def test_offshore_log_is_empty(self):
        self.assertEqual(
            parse_bdlisa_log(HEADER + b"<ListeEntites/>" + FOOTER),
            BdlisaLog("3", frozenset()),
        )

    def test_rejects_invalid_or_unexpected_results(self):
        for payload in (
            b"\xff",
            b"<invalid",
            b"<ExceptionReport/>",
            HEADER + FOOTER,
            HEADER + b"<ListeEntites><Entite/></ListeEntites>" + FOOTER,
            b"<!DOCTYPE ResultatLog>" + HEADER + b"<ListeEntites/>" + FOOTER,
            # UTF-16 without BOM decodes as UTF-8 with NULs that hide the declarations.
            (
                '<?xml version="1.0" encoding="UTF-16LE"?><!DOCTYPE r [<!ENTITY a "A">]>'
                "<ResultatLog><Donnee><Version>&a;</Version></Donnee><ListeEntites/></ResultatLog>"
            ).encode("utf-16-le"),
            b" " * (MAX_LOG_BYTES + 1),
        ):
            with self.subTest(payload=payload[:64]), self.assertRaises(ApiResponseError):
                parse_bdlisa_log(payload)

class BdlisaRequestTests(IsolatedAsyncioTestCase):
    async def test_wps_axis_order_and_empty_result(self):
        client = AsyncMock()
        client.get_xml.return_value = HEADER + b"<ListeEntites/>" + FOOTER
        self.assertEqual(await fetch_bdlisa_log(client, 46, -4), BdlisaLog("3", frozenset()))
        client.get_xml.assert_awaited_once_with(WPS_URL, {
            "Service": "WPS",
            "Version": "1.0.0",
            "Request": "Execute",
            "Identifier": "log_hydro",
            "DataInputs": "X=-4;Y=46;CRS=EPSG:4326",
            "RawDataOutput": "log@MimeType=application/xml",
        })

    async def test_rejects_coordinates_before_request(self):
        client = AsyncMock()
        with self.assertRaises(ValueError):
            await fetch_bdlisa_log(client, float("nan"), 2)
        client.get_xml.assert_not_awaited()
