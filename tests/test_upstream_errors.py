"""Upstream text in exception messages (#203): bounded and on one line.

Every case is synthetic.
"""
from datetime import datetime, timezone
import unittest

from custom_components.hydrofrance.api.http import (
    MAX_ERROR_TEXT, ApiResponseError, bounded_text,
)
from custom_components.hydrofrance.api.vigicrues import parse_bulletin

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


class BoundedTextTests(unittest.TestCase):
    def test_plain_text_is_kept(self):
        self.assertEqual(bounded_text("Code inconnu : LC185"), "Code inconnu : LC185")

    def test_controls_and_separators_become_one_space(self):
        value = "a\nb\r\nc\td\x00e\x1b[31mf\u2028g\u202eh\u00a0i  \t j"
        self.assertEqual(bounded_text(value), "a b c d e [31mf g h i j")

    def test_length_is_bounded(self):
        text = bounded_text("x" * 10_000)
        self.assertEqual(len(text), MAX_ERROR_TEXT)
        self.assertTrue(text.endswith("..."))
        self.assertEqual(bounded_text("y" * MAX_ERROR_TEXT), "y" * MAX_ERROR_TEXT)
        self.assertEqual(len(bounded_text("z" * 50, limit=10)), 10)

    def test_combining_marks_are_capped(self):
        self.assertEqual(bounded_text("A" + "\u0301" * 500 + "B"), "A\u0301\u0301B")
        self.assertEqual(bounded_text("A" + "\u0301" * 10_000 + "B"), "A\u0301\u0301...")
        self.assertEqual(bounded_text("e\u0301t\u00e9"), "e\u0301t\u00e9")

    def test_huge_value_is_read_partially(self):
        import time
        start = time.perf_counter()
        text = bounded_text("x" * 10_000_000)
        self.assertLess(time.perf_counter() - start, 0.05)
        self.assertEqual(len(text), MAX_ERROR_TEXT)
        self.assertEqual(bounded_text("a" + " " * 10_000 + "b"), "a...")

    def test_limit_must_leave_room(self):
        with self.assertRaises(ValueError):
            bounded_text("x" * 10, limit=3)
        self.assertEqual(bounded_text("x" * 10, limit=4), "x...")

    def test_non_text_is_empty(self):
        for value in (None, 3, ["a"], {"a": 1}, b"a"):
            with self.subTest(value=value):
                self.assertEqual(bounded_text(value), "")

    def test_every_response_error_message_is_bounded(self):
        error = ApiResponseError("bad\nline\x00" + "x" * 5_000, status=500)
        message = str(error)
        self.assertNotIn("\n", message)
        self.assertNotIn("\x00", message)
        self.assertEqual(len(message), 2 * MAX_ERROR_TEXT)
        self.assertEqual(error.status, 500)
        self.assertEqual(str(ApiResponseError()), "Unexpected upstream response")

    def test_vigicrues_error_body_is_bounded(self):
        payload = [{"error_msg": "Problème\nInjected: line\x1b[0m" + "!" * 5_000, "code": 400}]
        with self.assertRaises(ApiResponseError) as caught:
            parse_bulletin(payload, NOW)
        message = str(caught.exception)
        self.assertTrue(message.startswith("Vigicrues error: Problème Injected: line"))
        self.assertNotIn("\n", message)
        self.assertNotIn("\x1b", message)
        self.assertLessEqual(len(message), len("Vigicrues error: ") + MAX_ERROR_TEXT)
        with self.assertRaises(ApiResponseError) as caught:
            parse_bulletin([{"error_msg": None}], NOW)
        self.assertEqual(str(caught.exception), "Vigicrues error: no detail")
