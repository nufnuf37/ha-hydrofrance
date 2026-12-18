"""Upstream links exposed to users (#203): only HTTPS links on an allowed host.

Every case is synthetic. A refused link becomes None and never raises.
"""
import unittest

from custom_components.hydrofrance.api.http import MAX_LINK_LENGTH, JsonClient, approved_link
from custom_components.hydrofrance.api.vigieau import DOCUMENT_HOSTS

HOST = "regleau.s3.gra.perf.cloud.ovh.net"
GOOD = f"https://{HOST}/arretes/2026/arrete-35-synthetic.pdf"


class ApprovedLinkTests(unittest.TestCase):
    def test_measured_host_is_the_only_document_host(self):
        self.assertEqual(DOCUMENT_HOSTS, frozenset({HOST}))

    def test_valid_link_is_kept(self):
        self.assertEqual(approved_link(GOOD, DOCUMENT_HOSTS), GOOD)
        self.assertEqual(approved_link(f"  {GOOD}  ", DOCUMENT_HOSTS), GOOD)
        self.assertEqual(approved_link(f"https://{HOST}:443/a.pdf", DOCUMENT_HOSTS), f"https://{HOST}:443/a.pdf")
        self.assertEqual(approved_link(f"https://{HOST.upper()}/a.pdf", DOCUMENT_HOSTS), f"https://{HOST.upper()}/a.pdf")

    def test_refused_links_become_none(self):
        refused = {
            "http": f"http://{HOST}/a.pdf",
            "javascript": "javascript:alert(1)",
            "data": "data:text/html,<script>alert(1)</script>",
            "relative": "/arretes/a.pdf",
            "scheme-relative": f"//{HOST}/a.pdf",
            "unknown host": "https://example.org/a.pdf",
            "suffix trap": f"https://{HOST}.evil.example/a.pdf",
            "prefix trap": f"https://evil{HOST}/a.pdf",
            "credentials": f"https://user:pass@{HOST}/a.pdf",
            "user only": f"https://user@{HOST}/a.pdf",
            "other port": f"https://{HOST}:8443/a.pdf",
            "invalid port": f"https://{HOST}:abc/a.pdf",
            "fragment": f"https://{HOST}/a.pdf#x",
            "inner space": f"https://{HOST}/a b.pdf",
            "newline": f"https://{HOST}/a.pdf\nSet-Cookie: x",
            "control": f"https://{HOST}/a\x00.pdf",
            "bidi": f"https://{HOST}/a\u202e.pdf",
            "too long": f"https://{HOST}/" + "a" * MAX_LINK_LENGTH,
            "empty": "   ",
        }
        for label, value in refused.items():
            with self.subTest(label):
                self.assertIsNone(approved_link(value, DOCUMENT_HOSTS))
        for value in (None, 3, ["x"], {"url": GOOD}, b"https://x"):
            with self.subTest(value=value):
                self.assertIsNone(approved_link(value, DOCUMENT_HOSTS))

    def test_transport_rule_is_unchanged(self):
        client = JsonClient(object(), allowed_hosts=frozenset({"api.example.org"}))
        client._validate_url("https://api.example.org/x?y=1")
        for url in ("http://api.example.org/x", "https://api.example.org:abc/x",
                    "https://u@api.example.org/x", "https://api.example.org/x#f"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                client._validate_url(url)
