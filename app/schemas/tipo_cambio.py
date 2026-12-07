"""
Esquemas Pydantic para consulta de tipo de cambio.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


TcDecimal = Annotated[Decimal, Field(max_digits=10, decimal_places=4)]


class TipoCambioHoyResponse(BaseModel):
    """Respuesta de solo lectura del tipo de cambio del día."""

    model_config = ConfigDict(from_attributes=True)

    Fecha: date = Field(..., description="Fecha del tipo de cambio")
    TcCompra: TcDecimal = Field(..., description="Tipo de cambio compra")
    TcVenta: TcDecimal = Field(..., description="Tipo de cambio venta")
