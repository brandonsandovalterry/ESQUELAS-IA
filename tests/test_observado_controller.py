import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("OPENAI_API_KEY", "test-key")

from app.controllers import observado_controller as controller


class ObservadoDatesTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_extraction_keeps_issue_and_subsanation_dates_separate(self):
        data = {
            "documentType": "esquela_observacion",
            "data": {
                "anioTitulo": "2026",
                "numeroTitulo": "2026-00000123",
                "fechaEmision": "25 de noviembre de 2026",
                "fechaObservacion": "16/02/2027",
                "fechaVencimiento": "23/02/2027",
                "montoLiquidado": "S/ 8.90",
            },
        }
        chat = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(data)))])
        with patch.object(controller, "pdf_to_data_urls", return_value=["data:image/png;base64,synthetic"]), patch.object(
            controller.client.chat.completions, "create", return_value=chat
        ) as create:
            response = await controller.extract_observado(b"%PDF-synthetic", "application/pdf", None, 3)
        result = json.loads(response.body)["data"]
        self.assertEqual(result["fechaEmision"], "25/11/2026")
        self.assertEqual(result["fechaObservacion"], "16/02/2027")
        self.assertEqual(result["fechaVencimiento"], "23/02/2027")
        self.assertEqual(result["montoLiquidado"], "8.90")
        self.assertEqual((result["anioTitulo"], result["numeroTitulo"]), ("2026", "00000123"))
        create.assert_called_once()

    def test_legacy_payload_retains_subsanation_without_fabricating_issuance(self):
        result = controller.ObservadoOut(data={"fechaObservacion": "16/02/2027"}).model_dump()["data"]
        self.assertIsNone(result["fechaEmision"])
        self.assertEqual(result["fechaObservacion"], "16/02/2027")

    def test_unprinted_or_impossible_issue_date_stays_unknown(self):
        self.assertIsNone(controller._norm_date_ddmmyyyy(None))
        self.assertIsNone(controller._norm_date_ddmmyyyy("31/02/2027"))
        self.assertEqual(controller._norm_titulo(None, "00000123"), (None, "00000123"))


if __name__ == "__main__":
    unittest.main()
