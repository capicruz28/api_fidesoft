# app/services/tipo_cambio_service.py
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from app.core.exceptions import DatabaseError, NotFoundError, ServiceError
from app.db.queries import execute_query
from app.services.base_service import BaseService

logger = logging.getLogger(__name__)

LIMA_TZ = ZoneInfo("America/Lima")

SELECT_TIPO_CAMBIO_POR_FECHA = """
SELECT TOP 1
    Fecha,
    TcCompra,
    TcVenta
FROM dbo.TipoCambio
WHERE Fecha = ?
"""


class TipoCambioService(BaseService):
    """Consulta de solo lectura del tipo de cambio por fecha."""

    @staticmethod
    def fecha_hoy_lima() -> date:
        """Fecha calendario actual en zona horaria America/Lima."""
        return datetime.now(LIMA_TZ).date()

    @staticmethod
    def _normalizar_fila(row: Dict[str, Any]) -> Dict[str, Any]:
        fecha = row.get("Fecha")
        if isinstance(fecha, datetime):
            fecha = fecha.date()

        tc_compra = row.get("TcCompra")
        tc_venta = row.get("TcVenta")
        if tc_compra is not None and not isinstance(tc_compra, Decimal):
            tc_compra = Decimal(str(tc_compra))
        if tc_venta is not None and not isinstance(tc_venta, Decimal):
            tc_venta = Decimal(str(tc_venta))

        return {
            "Fecha": fecha,
            "TcCompra": tc_compra,
            "TcVenta": tc_venta,
        }

    @staticmethod
    @BaseService.handle_service_errors
    async def obtener_tipo_cambio_por_fecha(
        fecha: date,
        *,
        no_encontrado_msg: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Obtiene el tipo de cambio para la fecha indicada.
        No utiliza registros de fechas anteriores como fallback.
        """
        try:
            rows = execute_query(SELECT_TIPO_CAMBIO_POR_FECHA, (fecha,))
        except DatabaseError as db_err:
            logger.error(
                "Error de BD al consultar tipo de cambio para %s: %s",
                fecha.isoformat(),
                db_err.detail,
            )
            raise ServiceError(
                status_code=500,
                detail="Error interno del servidor",
                internal_code="TIPO_CAMBIO_DB_ERROR",
            ) from db_err

        if not rows:
            detail = no_encontrado_msg or (
                f"No existe tipo de cambio registrado para la fecha {fecha.isoformat()}."
            )
            raise NotFoundError(
                detail=detail,
                internal_code="TIPO_CAMBIO_NOT_FOUND",
            )

        return TipoCambioService._normalizar_fila(rows[0])

    @staticmethod
    @BaseService.handle_service_errors
    async def obtener_tipo_cambio_hoy() -> Dict[str, Any]:
        """
        Obtiene el tipo de cambio cuya Fecha coincide con el día actual en Lima.
        No utiliza registros de fechas anteriores como fallback.
        """
        fecha_consulta = TipoCambioService.fecha_hoy_lima()
        return await TipoCambioService.obtener_tipo_cambio_por_fecha(
            fecha_consulta,
            no_encontrado_msg=(
                "No existe tipo de cambio registrado para la fecha actual."
            ),
        )
