import os
import unittest
import json
from types import SimpleNamespace
from unittest.mock import patch

# El controlador inicializa el cliente OpenAI al importarse; estas pruebas no lo usan.
os.environ.setdefault("OPENAI_API_KEY", "test-key")

from app.controllers.inscrito_controller import AnotacionData, AnotacionOut, norm_amount
from app.controllers import inscrito_controller as controller


class AnotacionInscripcionAmountsTests(unittest.TestCase):
    def test_output_includes_paid_charged_and_refundable_amounts(self):
        response = AnotacionOut(
            data=AnotacionData(
                montoInscripcion="1900.00",
                montoCobrado="1752.20",
                montoDevolucion="147.80",
            )
        )

        self.assertEqual(
            response.model_dump()["data"],
            {
                "anioTitulo": None,
                "numeroTitulo": None,
                "oficinaRegistral": None,
                "seccionRegistral": None,
                "numeroPartida": None,
                "partidasInscritas": None,
                "fechaPresentacion": None,
                "montoInscripcion": "1900.00",
                "montoCobrado": "1752.20",
                "montoDevolucion": "147.80",
                "fechaInscripcion": None,
                "nombreRegistrador": None,
            },
        )

    def test_amount_normalization_preserves_each_document_value(self):
        self.assertEqual(norm_amount("S/ 1,900.00"), "1900.00")
        self.assertEqual(norm_amount("S/ 1,752.20"), "1752.20")
        self.assertEqual(norm_amount("S/ 147.80"), "147.80")

    def test_all_current_act_parts_are_preserved_without_duplicates(self):
        self.assertEqual(controller.norm_partidas(["12796684", "12796742", "12796684"]), ["12796684", "12796742"])
        self.assertEqual(controller.norm_partidas([" p12345678 "]), ["P12345678"])
        for invalid in [None, [], ["12796684", "E0002"], ["12796684", "1279-6742"], ["123"]]:
            self.assertIsNone(controller.norm_partidas(invalid))


class AnotacionInscripcionExtractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_call_extracts_both_parts_and_keeps_printed_date(self):
        raw = {"documentType": "anotacion_inscripcion", "data": {
            "anioTitulo": "2026", "numeroTitulo": "00000131", "numeroPartida": "12796684",
            "partidasInscritas": ["12796684", "12796742", "12796684"],
            "fechaPresentacion": "13/11/2026", "fechaInscripcion": "14 de noviembre de 2026",
            "montoCobrado": "S/ 367.00", "montoDevolucion": "S/ 0.00"}}
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(raw)))])
        with patch.object(controller, "pdf_to_data_urls", return_value=["data:image/png;base64,synthetic"]), patch.object(
            controller.client.chat.completions, "create", return_value=response
        ) as create:
            actual = await controller.extract_anotacion(b"%PDF-synthetic", "application/pdf", None, 3)
        data = json.loads(actual.body)["data"]
        self.assertEqual(data["partidasInscritas"], ["12796684", "12796742"])
        self.assertEqual(data["numeroPartida"], "12796684")
        self.assertEqual(data["fechaInscripcion"], "14/11/2026")
        self.assertEqual(data["fechaPresentacion"], "13/11/2026")
        self.assertEqual((data["montoCobrado"], data["montoDevolucion"]), ("367.00", "0.00"))
        create.assert_called_once()


if __name__ == "__main__":
    unittest.main()
