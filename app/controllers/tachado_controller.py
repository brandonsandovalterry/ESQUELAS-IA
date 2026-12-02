import json
import re
from decimal import Decimal, InvalidOperation
from fastapi import HTTPException
from fastapi.responses import JSONResponse

from app.config.settings import client, OPENAI_MODEL
from app.utils.media_utils import bytes_to_data_url, pdf_to_data_urls, build_message_content

SYSTEM_PROMPT = """Eres un extractor experto de documentos SUNARP (Perú).
Analiza una ESQUELA DE Tacha (tacha especial / tacha por caducidad) y devuelve SOLO JSON.

Reglas:
- NUNCA incluyas texto fuera del JSON.
- Si un dato no está visible, usa null (no inventes).
- Un importe explícito de cero es válido: devuelve "0.00"; no lo confundas con null.
- Formato objetivo: numero de título como string tal cual aparece (aaaa-nnnnnnnn).
- 'Derechos por devolver' como monto string con 2 decimales (ej: "37.20").

Esquema objetivo:
{
  "documentType": "tacha",
  "data": {
    "numeroTitulo": string|null,
    "derechosPorDevolver": string|null
  }
}

Pistas de extracción:
- Encabezado suele decir: "TACHA ...", "TACHA POR CADUCIDAD...", etc.
- Número de título aparece como: "Número de título : aaaa-nnnnnnnn".
- Monto devolver aparece como: "Derechos por devolver : S/ xx.xx".
- Ignora otros montos (pagados, cobrados). SOLAMENTE 'Derechos por devolver'.
"""

def _amount_or_none(monto: str | int | float | None) -> float | None:
    if isinstance(monto, bool) or not isinstance(monto, (str, int, float)):
        return None
    s = re.sub(r"^S/\.?\s*", "", str(monto).strip(), flags=re.IGNORECASE)
    s = re.sub(r"\s*soles$", "", s, flags=re.IGNORECASE).strip()
    if re.fullmatch(r"\d+,\d{1,2}", s):
        s = s.replace(",", ".")
    if not re.fullmatch(r"\d+(?:,\d{3})*(?:\.\d{1,2})?", s):
        return None
    try:
        value = Decimal(s.replace(",", ""))
        if not value.is_finite() or value < 0 or value > Decimal("9999999999.99"):
            return None
        return float(value.quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


def _to_float_2(monto: str | None) -> float:
    # Compatibilidad numérica del API anterior; la presencia viaja por separado.
    value = _amount_or_none(monto)
    return value if value is not None else 0.0

async def extract_tachado(file_content: bytes, content_type: str, model_override: str | None, max_pages: int):
    is_pdf = (content_type.lower() == "application/pdf")
    is_img = content_type.lower().startswith("image/")
    if not (is_pdf or is_img):
        raise HTTPException(status_code=400, detail="Sube una imagen (jpg/png) o un PDF.")

    # Render a data URLs
    if is_pdf:
        image_urls = pdf_to_data_urls(file_content, max_pages=max_pages, dpi=200)
        if not image_urls:
            raise HTTPException(status_code=500, detail="No se pudieron renderizar páginas del PDF.")
    else:
        mime = content_type or "image/png"
        image_urls = [bytes_to_data_url(file_content, mime)]

    effective_model = model_override or OPENAI_MODEL

    try:
        chat = client.chat.completions.create(
            model=effective_model,
            response_format={"type": "json_object"},
            messages=[{
                "role": "user",
                "content": build_message_content(SYSTEM_PROMPT, image_urls)
            }]
        )
        raw = chat.choices[0].message.content
        data = json.loads(raw)

        # saneo y normalización
        data.setdefault("documentType", "tacha")
        data.setdefault("data", {})
        numero = data["data"].get("numeroTitulo")
        devolver_raw = data["data"].get("derechosPorDevolver")

        devolver_num = _amount_or_none(devolver_raw)

        normalized = {
            "documentType": "tacha",
            "data": {
                "numeroTitulo": numero if numero else None,
                "derechosPorDevolver": devolver_num if devolver_num is not None else 0.0,
                "derechosPorDevolverConfirmado": devolver_num is not None,
            }
        }
        return JSONResponse(normalized)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
