"""
Endpoints de consulta del tipo de cambio.

Protegidos exclusivamente con API Key (X-API-Key). No usan JWT ni RoleChecker.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.core.api_key import verify_api_key
from app.schemas.tipo_cambio import TipoCambioHoyResponse
from app.services.tipo_cambio_service import TipoCambioService

router = APIRouter()

_FECHA_ISO_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


def _parse_fecha_iso(fecha_str: str) -> date:
    """Acepta únicamente YYYY-MM-DD sin conversiones ambiguas."""
    try:
        return date.fromisoformat(fecha_str)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha debe tener formato YYYY-MM-DD.",
        ) from exc


@router.get(
    "/hoy",
    response_model=TipoCambioHoyResponse,
    summary="Tipo de cambio del día",
    description=(
        "Devuelve el tipo de cambio registrado para la fecha actual "
        "(zona horaria America/Lima). Requiere encabezado X-API-Key."
    ),
    dependencies=[Depends(verify_api_key)],
    responses={
        401: {"description": "API Key inválida o ausente"},
        404: {"description": "No hay tipo de cambio para la fecha actual"},
        503: {"description": "API Key no configurada en el servidor"},
    },
)
async def obtener_tipo_cambio_hoy() -> TipoCambioHoyResponse:
    data = await TipoCambioService.obtener_tipo_cambio_hoy()
    return TipoCambioHoyResponse(**data)


@router.get(
    "/fecha/{fecha}",
    response_model=TipoCambioHoyResponse,
    summary="Tipo de cambio por fecha",
    description=(
        "Devuelve el tipo de cambio registrado para la fecha indicada "
        "(formato ISO YYYY-MM-DD). Requiere encabezado X-API-Key."
    ),
    dependencies=[Depends(verify_api_key)],
    responses={
        401: {"description": "API Key inválida o ausente"},
        404: {"description": "No hay tipo de cambio para la fecha indicada"},
        422: {"description": "Formato de fecha inválido"},
        503: {"description": "API Key no configurada en el servidor"},
    },
)
async def obtener_tipo_cambio_por_fecha(
    fecha: str = Path(
        ...,
        pattern=_FECHA_ISO_PATTERN,
        description="Fecha en formato ISO YYYY-MM-DD",
        examples=["2026-12-05"],
    ),
) -> TipoCambioHoyResponse:
    fecha_consulta = _parse_fecha_iso(fecha)
    data = await TipoCambioService.obtener_tipo_cambio_por_fecha(fecha_consulta)
    return TipoCambioHoyResponse(**data)
