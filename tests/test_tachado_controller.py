import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("OPENAI_API_KEY", "test-key")

from app.controllers import tachado_controller as controller


class TachaAmountTests(unittest.TestCase):
    def test_explicit_zero_and_positive_amounts_are_distinct_from_missing(self):
        for raw, expected in [("0.00", 0.0), (0, 0.0), ("S/. 0.00 soles", 0.0),
                              ("S/ 37,20", 37.2), ("1,234.50", 1234.5),
                              (None, None), ("", None), ("no visible", None),
                              ("-5.00", None), (True, None), ("NaN", None),
                              ("1.2.3", None), ("10000000000.00", None)]:
            with self.subTest(raw=raw):
                self.assertEqual(controller._amount_or_none(raw), expected)


class TachaExtractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_presence_is_returned_without_changing_legacy_numeric_contract(self):
        for raw, amount, present in [("S/ 0.00", 0.0, True), ("37.20", 37.2, True),
                                     (None, 0.0, False), ("", 0.0, False),
                                     ("ilegible", 0.0, False), ("-5.00", 0.0, False)]:
            with self.subTest(raw=raw):
                data = {"documentType": "tacha", "data": {
                    "numeroTitulo": "2026-00000130", "derechosPorDevolver": raw}}
                response = SimpleNamespace(choices=[SimpleNamespace(
                    message=SimpleNamespace(content=json.dumps(data)))])
                with patch.object(controller, "pdf_to_data_urls", return_value=["data:image/png;base64,synthetic"]), patch.object(
                    controller.client.chat.completions, "create", return_value=response
                ) as create:
                    actual = await controller.extract_tachado(b"%PDF-synthetic", "application/pdf", None, 3)
                self.assertEqual(json.loads(actual.body)["data"], {
                    "numeroTitulo": "2026-00000130", "derechosPorDevolver": amount,
                    "derechosPorDevolverConfirmado": present})
                create.assert_called_once()


if __name__ == "__main__":
    unittest.main()
