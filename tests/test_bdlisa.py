"""Contract tests for the BDLISA XML subset."""
from unittest import TestCase

from custom_components.hydrofrance.api.bdlisa import MAX_LOG_BYTES, BdlisaLog, parse_bdlisa_log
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
            b" " * (MAX_LOG_BYTES + 1),
        ):
            with self.subTest(payload=payload[:64]), self.assertRaises(ApiResponseError):
                parse_bdlisa_log(payload)
