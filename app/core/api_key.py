# app/core/api_key.py
"""
Validación centralizada de API Key para endpoints de integración externa.

Se aplica únicamente mediante Depends/Security en las rutas que lo requieran.
No afecta JWT, OAuth2 ni RoleChecker.
"""

from __future__ import annotations

import logging
import secrets
from typing import Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

logger = logging.getLogger(__name__)

API_KEY_HEADER_NAME = "X-API-Key"

api_key_header = APIKeyHeader(
    name=API_KEY_HEADER_NAME,
    auto_error=False,
    description="API Key para acceso a endpoints de integración.",
)


def _keys_match(provided: str, expected: str) -> bool:
    """
    Comparación en tiempo constante.
    Evita ValueError en versiones de Python donde compare_digest
    exige longitudes iguales.
    """
    try:
        return secrets.compare_digest(provided, expected)
    except (TypeError, ValueError):
        return False


async def verify_api_key(
    api_key: Optional[str] = Security(api_key_header),
) -> None:
    """
    Valida el encabezado X-API-Key contra TIPO_CAMBIO_API_KEY.

    - 503 si la clave no está configurada en el servidor.
    - 401 si está ausente o es incorrecta.
    Nunca registra ni devuelve el valor de la clave.
    """
    expected = (settings.TIPO_CAMBIO_API_KEY or "").strip()
    if not expected:
        logger.error(
            "TIPO_CAMBIO_API_KEY no está configurada; endpoint de tipo de cambio no disponible."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Servicio de tipo de cambio no disponible.",
        )

    provided = (api_key or "").strip()
    if not provided or not _keys_match(provided, expected):
        logger.warning("Solicitud rechazada: API Key inválida o ausente.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key inválida o ausente.",
        )
