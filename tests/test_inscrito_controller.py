import os
import unittest

# El controlador inicializa el cliente OpenAI al importarse; estas pruebas no lo usan.
os.environ.setdefault("OPENAI_API_KEY", "test-key")

from app.controllers.inscrito_controller import AnotacionData, AnotacionOut, norm_amount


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


if __name__ == "__main__":
    unittest.main()
