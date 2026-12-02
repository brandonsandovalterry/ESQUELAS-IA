import json
import re
from datetime import datetime
from typing import Optional, List

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config.settings import client, OPENAI_MODEL
from app.utils.media_utils import (
    bytes_to_data_url,
    pdf_to_data_urls,
    build_message_content,
)

SYSTEM_PROMPT_OBSERVADO = """Eres un extractor experto de documentos SUNARP (Perú).
Analiza la imagen de una ESQUELA DE OBSERVACIÓN y devuelve SOLO JSON (sin texto adicional).

Reglas:
- No inventes datos: si un valor no está visible → null.
- Montos como string con 2 decimales. Ej: "8.90".
- Fechas en formato dd/MM/yyyy.
- No calcules montos, solo extrae lo impreso.
- IMPORTANTÍSIMO: "numeroTitulo" debe contener SOLO el correlativo (solo dígitos), NUNCA incluir el año ni guiones.
  Si ves "aaaa-nnnnnnnn", entonces anioTitulo="aaaa" y numeroTitulo="nnnnnnnn".

Esquema esperado:
{
  "documentType": "esquela_observacion",
  "data": {
    "anioTitulo": string|null,
    "numeroTitulo": string|null,
    "fechaEmision": string|null,
    "fechaObservacion": string|null,
    "fechaVencimiento": string|null,
    "montoLiquidado": string|null
  }
}

Pistas:
- “Número de título : aaaa-nnnnnnnn” → año y número de título (correlativo).
- La fecha de emisión propia de la esquela (por ejemplo “LIMA, 25 de noviembre de 2026” al pie, o “Fecha de observación”) → fechaEmision.
- fechaEmision NO es la presentación, vencimiento ni el plazo para subsanar. Si no aparece una fecha de emisión explícita, devuelve null.
- “Subsanar y pagar mayor derecho hasta el:” → fechaObservacion.
- “Fecha de vencimiento:” → fechaVencimiento.
- “Derechos pendientes de pago” o “Monto liquidado” → montoLiquidado (ej. “S/ 8.90”).
"""

# --------- Modelos ----------
class ObservadoData(BaseModel):
    anioTitulo: Optional[str] = None
    numeroTitulo: Optional[str] = None
    fechaEmision: Optional[str] = None  # Emisión propia, no plazo de subsanación.
    fechaObservacion: Optional[str] = None  # dd/MM/yyyy
    fechaVencimiento: Optional[str] = None  # dd/MM/yyyy
    montoLiquidado: Optional[str] = None    # "###.##"


class ObservadoOut(BaseModel):
    documentType: str = Field(default="esquela_observacion")
    data: ObservadoData = Field(default_factory=ObservadoData)


# --------- Normalización ----------
def _norm_amount(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    raw = (
        str(s).upper()
        .replace("S/.", "")
        .replace("S/", "")
        .replace("SOLES", "")
        .replace(" ", "")
        .strip()
    )
    # 1.234,56 -> 1234.56 ; 1,234.56 -> 1234.56 ; 8.90 -> 8.90
    if raw.count(",") == 1 and raw.count(".") >= 1:
        raw = raw.replace(",", "")
    elif raw.count(",") == 1 and raw.count(".") == 0:
        raw = raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", "")

    try:
        return f"{float(raw):.2f}"
    except Exception:
        return None


_DATE_RX = re.compile(r"(\d{1,2})[\/\-. ](\d{1,2})[\/\-. ](\d{2,4})")
_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def _norm_date_ddmmyyyy(s: Optional[str]) -> Optional[str]:
    if not s:
        return None

    txt = str(s).strip()

    # “16 de octubre de 2025”
    mtxt = re.search(
        r"(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóú]+)\s+de\s+(\d{4})",
        txt,
        re.IGNORECASE,
    )
    if mtxt:
        d, month_name, y = mtxt.groups()
        mn = _MONTHS.get(month_name.lower())
        if mn:
            try:
                return datetime(int(y), int(mn), int(d)).strftime("%d/%m/%Y")
            except Exception:
                pass

    # dd/mm/yyyy (o variantes)
    m = _DATE_RX.search(txt)
    if m:
        d, mn, y = m.groups()
        if len(y) == 2:
            y = "20" + y if int(y) < 50 else "19" + y
        try:
            return datetime(int(y), int(mn), int(d)).strftime("%d/%m/%Y")
        except Exception:
            return None

    return None


# ✅ REGLA FINAL (IDENTIFICADA POR LA IMAGEN):
# "Número de título" viene como "AAAA-NNNNNNNN" => separar SIEMPRE por guion y
# forzar numeroTitulo = SOLO NNNNNNNN (solo dígitos)
_TITULO_SPLIT_RX = re.compile(r"^\s*(\d{4})\s*[-–—]\s*([0-9]{1,})\s*$")
_ONLY_DIGITS_RX = re.compile(r"^\s*([0-9]+)\s*$")


def _is_valid_year(y: str) -> bool:
    if not (y and y.isdigit() and len(y) == 4):
        return False
    yi = int(y)
    return 1900 <= yi <= 2099


def _norm_titulo(anio: Optional[str], numero: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """
    Regla rigurosa SUNARP:
    - Si numeroTitulo viene "AAAA-NNNNN..." => anioTitulo=AAAA y numeroTitulo=NNNN... (sin guion).
    - Si viene solo dígitos => se mantiene como numeroTitulo (NO se inventa año, NO se parte).
    - Si viene con texto raro => numeroTitulo=None.
    """
    if not numero:
        return (anio, None)

    raw = str(numero).strip()

    # Caso principal: "2026-00505052"
    m = _TITULO_SPLIT_RX.match(raw)
    if m:
        y, n = m.group(1), m.group(2)
        if _is_valid_year(y):
            return (y, n)
        return (anio, n)

    # Si ya viene solo dígitos (ej "00505052"), lo respetamos
    md = _ONLY_DIGITS_RX.match(raw)
    if md:
        return (anio, md.group(1))

    # Cualquier otro formato => inválido
    return (anio, None)


def _repair_json_block(txt: str) -> dict:
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        start = txt.find("{")
        end = txt.rfind("}")
        if start != -1 and end != -1:
            return json.loads(txt[start : end + 1])
        raise


# --------- Controller ----------
async def extract_observado(
    file_content: bytes,
    content_type: str,
    model_override: Optional[str],
    max_pages: int,
):
    """
    Extrae JSON desde 'Esquela de Observación' (imagen o PDF).
    """
    is_pdf = (content_type.lower() == "application/pdf")
    is_img = content_type.lower().startswith("image/")
    if not (is_pdf or is_img):
        raise HTTPException(status_code=400, detail="Sube una imagen (jpg/png) o un PDF.")

    # Convertir a data URLs
    if is_pdf:
        image_urls: List[str] = pdf_to_data_urls(file_content, max_pages=max_pages, dpi=200)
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
            messages=[
                {
                    "role": "user",
                    "content": build_message_content(SYSTEM_PROMPT_OBSERVADO, image_urls),
                }
            ],
        )
        json_text = chat.choices[0].message.content or "{}"
        raw_data = _repair_json_block(json_text)

        # Validación y saneo
        validated = ObservadoOut(**raw_data)
        d = validated.data

        # ✅ REGLA OBLIGATORIA: numeroTitulo NO puede incluir el año ni guiones
        d.anioTitulo, d.numeroTitulo = _norm_titulo(d.anioTitulo, d.numeroTitulo)

        d.fechaEmision = _norm_date_ddmmyyyy(d.fechaEmision)
        d.fechaObservacion = _norm_date_ddmmyyyy(d.fechaObservacion)
        d.fechaVencimiento = _norm_date_ddmmyyyy(d.fechaVencimiento)
        d.montoLiquidado = _norm_amount(d.montoLiquidado)

        return JSONResponse(validated.model_dump())

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Extractor observado falló: {e.__class__.__name__}: {str(e)[:500]}",
        )
