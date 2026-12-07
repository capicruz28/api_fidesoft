"""
Pruebas del endpoint GET /v1/tipo-cambio/hoy (API Key + consulta mockeada).
"""

from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

# Variables mínimas antes de importar la app (Settings + validate_security_settings).
os.environ.setdefault("SECRET_KEY", "test-secret-key-minimum-32-characters!")
os.environ.setdefault("TIPO_CAMBIO_API_KEY", "test-tipo-cambio-api-key-value")
os.environ.setdefault("ENVIRONMENT", "development")

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.exceptions import DatabaseError
from app.main import app
from app.api.deps import get_current_active_user, RoleChecker
from app.core.auth import oauth2_scheme
from app.services.tipo_cambio_service import (
    SELECT_TIPO_CAMBIO_POR_FECHA,
    TipoCambioService,
)

VALID_API_KEY = "test-tipo-cambio-api-key-value"
ENDPOINT = "/v1/tipo-cambio/hoy"
ENDPOINT_FECHA = "/v1/tipo-cambio/fecha/{fecha}"
LIMA_TZ = ZoneInfo("America/Lima")


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def restore_api_key():
    """Asegura que la API Key de settings quede restaurada tras cada test."""
    original = settings.TIPO_CAMBIO_API_KEY
    settings.TIPO_CAMBIO_API_KEY = VALID_API_KEY
    yield
    settings.TIPO_CAMBIO_API_KEY = original


def _sample_row(fecha: date | None = None) -> dict:
    return {
        "Fecha": fecha or date(2026, 12, 7),
        "TcCompra": Decimal("3.3650"),
        "TcVenta": Decimal("3.3750"),
    }


# ---------------------------------------------------------------------------
# 1. API Key válida y registro existente → 200
# ---------------------------------------------------------------------------
def test_tipo_cambio_hoy_ok(client):
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row()],
    ) as mock_query:
        response = client.get(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})

    assert response.status_code == 200
    body = response.json()
    assert body["Fecha"] == "2026-12-07"
    assert float(body["TcCompra"]) == pytest.approx(3.3650)
    assert float(body["TcVenta"]) == pytest.approx(3.3750)
    mock_query.assert_called_once()


# ---------------------------------------------------------------------------
# 2. API Key ausente → 401
# ---------------------------------------------------------------------------
def test_tipo_cambio_sin_api_key(client):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(ENDPOINT)

    assert response.status_code == 401
    assert "API Key" in response.json()["detail"]
    mock_query.assert_not_called()


# ---------------------------------------------------------------------------
# 3. API Key incorrecta → 401
# ---------------------------------------------------------------------------
def test_tipo_cambio_api_key_incorrecta(client):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(ENDPOINT, headers={"X-API-Key": "clave-incorrecta"})

    assert response.status_code == 401
    assert "API Key" in response.json()["detail"]
    mock_query.assert_not_called()


# ---------------------------------------------------------------------------
# 4. API Key no configurada → 503
# ---------------------------------------------------------------------------
def test_tipo_cambio_api_key_no_configurada(client):
    settings.TIPO_CAMBIO_API_KEY = ""
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(ENDPOINT, headers={"X-API-Key": "cualquier-valor"})

    assert response.status_code == 503
    assert "no disponible" in response.json()["detail"].lower()
    mock_query.assert_not_called()


# ---------------------------------------------------------------------------
# 5. Registro inexistente para hoy → 404
# ---------------------------------------------------------------------------
def test_tipo_cambio_sin_registro(client):
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[],
    ):
        response = client.get(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})

    assert response.status_code == 404
    body = response.json()
    assert "tipo de cambio" in body["detail"].lower()
    assert body.get("error_code") == "TIPO_CAMBIO_NOT_FOUND"


# ---------------------------------------------------------------------------
# 6. Error de conexión SQL → 500 sanitizado
# ---------------------------------------------------------------------------
def test_tipo_cambio_error_sql(client):
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        side_effect=DatabaseError(detail="Error de conexión: login failed"),
    ):
        response = client.get(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})

    assert response.status_code == 500
    body = response.json()
    assert body["detail"] == "Error interno del servidor"
    assert "login failed" not in body["detail"].lower()


# ---------------------------------------------------------------------------
# 7. Métodos de escritura no permitidos
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_tipo_cambio_metodos_no_permitidos(client, method):
    request_method = getattr(client, method)
    response = request_method(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})
    assert response.status_code == 405


# ---------------------------------------------------------------------------
# 8. La consulta usa la fecha de America/Lima
# ---------------------------------------------------------------------------
def test_tipo_cambio_usa_fecha_america_lima(client):
    expected_fecha = date(2026, 12, 7)

    with patch.object(
        TipoCambioService, "fecha_hoy_lima", return_value=expected_fecha
    ) as mock_fecha, patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row(expected_fecha)],
    ) as mock_query:
        response = client.get(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})

    assert response.status_code == 200
    mock_fecha.assert_called()
    args, _kwargs = mock_query.call_args
    assert args[0] == SELECT_TIPO_CAMBIO_POR_FECHA
    assert args[1] == (expected_fecha,)


def test_fecha_hoy_lima_usa_zoneinfo_lima():
    fixed_now = datetime(2026, 12, 7, 23, 30, tzinfo=LIMA_TZ)
    with patch("app.services.tipo_cambio_service.datetime") as mock_datetime:
        mock_datetime.now.return_value = fixed_now
        assert TipoCambioService.fecha_hoy_lima() == date(2026, 12, 7)
        mock_datetime.now.assert_called_once_with(LIMA_TZ)


# ---------------------------------------------------------------------------
# 9. Validación de API Key ocurre antes de consultar SQL
# ---------------------------------------------------------------------------
def test_api_key_antes_que_sql(client):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(ENDPOINT, headers={"X-API-Key": "wrong"})

    assert response.status_code == 401
    mock_query.assert_not_called()


# ---------------------------------------------------------------------------
# 10. Endpoints JWT existentes no pierden su autenticación
# ---------------------------------------------------------------------------
def test_endpoints_jwt_siguen_intactos():
    """Verifica que las dependencias JWT/roles no fueron alteradas ni aplicadas al nuevo endpoint."""
    assert oauth2_scheme is not None
    assert callable(get_current_active_user)
    assert RoleChecker(["Administrador"]) is not None

    # El router de tipo-cambio no debe exigir JWT
    tipo_cambio_routes = [
        r
        for r in app.routes
        if getattr(r, "path", "") == "/v1/tipo-cambio/hoy"
    ]
    assert len(tipo_cambio_routes) == 1
    route = tipo_cambio_routes[0]
    dependant_names = []
    for dep in route.dependant.dependencies:
        call = dep.call
        dependant_names.append(getattr(call, "__name__", str(call)))

    assert "verify_api_key" in dependant_names
    assert "get_current_active_user" not in dependant_names

    # Un endpoint JWT representativo sigue usando get_current_active_user
    conexion_routes = [
        r for r in app.routes if getattr(r, "path", "") == "/v1/conexion/buscar"
    ]
    assert conexion_routes
    conexion_dep_names = [
        getattr(d.call, "__name__", str(d.call))
        for d in conexion_routes[0].dependant.dependencies
    ]
    assert "get_current_active_user" in conexion_dep_names
    assert "verify_api_key" not in conexion_dep_names


def test_openapi_documenta_x_api_key(client):
    """OpenAPI debe documentar X-API-Key en ambos endpoints de tipo de cambio."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()

    paths = spec.get("paths", {})
    hoy = paths.get("/v1/tipo-cambio/hoy", {}).get("get", {})
    por_fecha = paths.get("/v1/tipo-cambio/fecha/{fecha}", {}).get("get", {})
    assert hoy, "Ruta /v1/tipo-cambio/hoy no registrada en OpenAPI"
    assert por_fecha, "Ruta /v1/tipo-cambio/fecha/{fecha} no registrada en OpenAPI"

    security_schemes = spec.get("components", {}).get("securitySchemes", {})
    api_key_schemes = [
        s for s in security_schemes.values()
        if s.get("type") == "apiKey" and s.get("name") == "X-API-Key"
    ]
    assert api_key_schemes, "Falta securityScheme X-API-Key en OpenAPI"

    assert hoy.get("security") == [{"APIKeyHeader": []}]
    assert por_fecha.get("security") == [{"APIKeyHeader": []}]


def test_debug_env_no_expone_api_key(client):
    response = client.get("/debug-env")
    assert response.status_code == 200
    body = response.json()
    assert "tipo_cambio_api_key_set" in body
    assert body["tipo_cambio_api_key_set"] is True
    assert VALID_API_KEY not in str(body)
    assert "TIPO_CAMBIO_API_KEY" not in body


# ---------------------------------------------------------------------------
# Ampliación: GET /tipo-cambio/fecha/{fecha}
# ---------------------------------------------------------------------------
def test_tipo_cambio_por_fecha_ok(client):
    fecha = date(2026, 12, 5)
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row(fecha)],
    ) as mock_query:
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-12-05"),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["Fecha"] == "2026-12-05"
    assert float(body["TcCompra"]) == pytest.approx(3.3650)
    assert float(body["TcVenta"]) == pytest.approx(3.3750)
    args, _kwargs = mock_query.call_args
    assert args[0] == SELECT_TIPO_CAMBIO_POR_FECHA
    assert args[1] == (fecha,)


def test_tipo_cambio_por_fecha_sin_registro(client):
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[],
    ):
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-12-05"),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 404
    body = response.json()
    assert "2026-12-05" in body["detail"]
    assert body.get("error_code") == "TIPO_CAMBIO_NOT_FOUND"


@pytest.mark.parametrize(
    "fecha_invalida",
    [
        "05-12-2026",
        "2026-13-01",
        "no-es-fecha",
        "2026-12-5",
        "20261205",
    ],
)
def test_tipo_cambio_por_fecha_formato_invalido(client, fecha_invalida):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(
            ENDPOINT_FECHA.format(fecha=fecha_invalida),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 422
    mock_query.assert_not_called()


def test_tipo_cambio_por_fecha_sin_api_key(client):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(ENDPOINT_FECHA.format(fecha="2026-12-05"))

    assert response.status_code == 401
    mock_query.assert_not_called()


def test_tipo_cambio_por_fecha_api_key_incorrecta(client):
    with patch("app.services.tipo_cambio_service.execute_query") as mock_query:
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-12-05"),
            headers={"X-API-Key": "clave-incorrecta"},
        )

    assert response.status_code == 401
    mock_query.assert_not_called()


def test_ambos_endpoints_usan_verify_api_key():
    def _dep_names(path: str) -> list[str]:
        routes = [r for r in app.routes if getattr(r, "path", "") == path]
        assert len(routes) == 1
        return [
            getattr(d.call, "__name__", str(d.call))
            for d in routes[0].dependant.dependencies
        ]

    hoy_deps = _dep_names("/v1/tipo-cambio/hoy")
    fecha_deps = _dep_names("/v1/tipo-cambio/fecha/{fecha}")
    assert "verify_api_key" in hoy_deps
    assert "verify_api_key" in fecha_deps
    assert "get_current_active_user" not in hoy_deps
    assert "get_current_active_user" not in fecha_deps


def test_tipo_cambio_por_fecha_sql_parametrizado(client):
    fecha = date(2026, 1, 15)
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row(fecha)],
    ) as mock_query:
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-01-15"),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 200
    assert "?" in SELECT_TIPO_CAMBIO_POR_FECHA
    assert mock_query.call_args.args[0] == SELECT_TIPO_CAMBIO_POR_FECHA
    assert mock_query.call_args.args[1] == (fecha,)


def test_tipo_cambio_por_fecha_no_usa_america_lima(client):
    fecha = date(2026, 12, 5)
    with patch.object(
        TipoCambioService, "fecha_hoy_lima"
    ) as mock_lima, patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row(fecha)],
    ) as mock_query:
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-12-05"),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 200
    mock_lima.assert_not_called()
    assert mock_query.call_args.args[1] == (fecha,)


def test_endpoint_hoy_sigue_funcionando_tras_ampliacion(client):
    """Confirma que /hoy no se rompió al agregar /fecha/{fecha}."""
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        return_value=[_sample_row()],
    ):
        response = client.get(ENDPOINT, headers={"X-API-Key": VALID_API_KEY})

    assert response.status_code == 200
    assert response.json()["Fecha"] == "2026-12-07"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_tipo_cambio_por_fecha_metodos_no_permitidos(client, method):
    request_method = getattr(client, method)
    response = request_method(
        ENDPOINT_FECHA.format(fecha="2026-12-05"),
        headers={"X-API-Key": VALID_API_KEY},
    )
    assert response.status_code == 405


def test_tipo_cambio_por_fecha_error_sql(client):
    with patch(
        "app.services.tipo_cambio_service.execute_query",
        side_effect=DatabaseError(detail="Error de conexión: login failed"),
    ):
        response = client.get(
            ENDPOINT_FECHA.format(fecha="2026-12-05"),
            headers={"X-API-Key": VALID_API_KEY},
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "Error interno del servidor"


