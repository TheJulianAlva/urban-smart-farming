"""
Servicio de Diagnóstico con Gemini Vision AI — Patrón Facade.

Pide a Gemini una respuesta estructurada según el esquema PlantDiagnosis.
"""

import logging
from typing import Literal

from fastapi import HTTPException, status
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger(__name__)

_client = genai.Client(api_key=settings.gemini_api_key)


class PlantDiagnosis(BaseModel):
    diagnosis: str = Field(description="Resumen del diagnóstico en una frase")
    suggested_treatment: str = Field(description="Tratamiento principal recomendado")
    confidence_percentage: float = Field(description="Certeza de 0 a 100")
    severity: Literal["Baja", "Moderada", "Alta"] = Field(description="Gravedad; 'Baja' si está sana")
    problem_name: str = Field(description="Nombre corto del problema o 'Planta saludable'")
    affected_area: str = Field(description="Parte de la planta afectada")
    problem_description: str = Field(description="Explicación de lo observado")
    recommendations: list[str] = Field(description="Acciones concretas")
    prevention_tips: list[str] = Field(description="Consejos de prevención")


_DIAGNOSIS_PROMPT = """
Eres un experto agrónomo y botanista. Analiza la imagen y diagnostica el estado de la planta.
Responde en español, para una persona que cultiva en casa.
Si la imagen no muestra una planta, indícalo en problem_name como "No se detectó una planta",
con confidence_percentage 0 y severity "Baja".
"""


async def analyze_plant_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
    """
    Analiza la imagen y devuelve los campos de PlantDiagnosis.

    Raises:
        HTTPException 503: Si Gemini no responde.
        HTTPException 502: Si la respuesta no cumple el esquema.
    """
    try:
        response = await _client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type), _DIAGNOSIS_PROMPT],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=PlantDiagnosis,
            ),
        )
    except Exception as exc:
        logger.error("Error al contactar Gemini (%s): %s", settings.gemini_model, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El servicio de diagnóstico IA no está disponible. Intenta más tarde.",
        ) from exc

    try:
        result = PlantDiagnosis.model_validate_json(response.text or "")
    except ValueError as exc:
        logger.error("Respuesta inesperada de Gemini: %r", response.text)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="La IA devolvió una respuesta inválida. Intenta con otra imagen.",
        ) from exc

    data = result.model_dump()
    data["confidence_percentage"] = min(100.0, max(0.0, data["confidence_percentage"]))
    return data
