"""Pruebas de main.py: rutas registradas y GET /health."""

import pytest
from fastapi.testclient import TestClient

from app import main


class FakeConnection:
    """Conexion falsa: guarda las sentencias o lanza el error que se le da."""

    def __init__(self, error=None):
        self.error = error
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def execute(self, sql):
        if self.error is not None:
            raise self.error
        self.executed.append(sql)


@pytest.fixture
def client():
    # Sin `with`: no se ejecuta el lifespan (migraciones e indexacion).
    return TestClient(main.app)


def test_the_app_registers_retrieve_and_health():
    # openapi() es la forma publica de listar rutas: app.routes cambia con
    # las versiones de FastAPI.
    paths = main.app.openapi()["paths"]
    assert "post" in paths["/retrieve"]
    assert "get" in paths["/health"]


def test_health_is_ok_when_the_database_answers(client, monkeypatch):
    connection = FakeConnection()
    monkeypatch.setattr(main, "_conectar", lambda: connection)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}
    assert connection.executed == ["SELECT 1"]


def test_health_returns_503_with_only_the_type_name(client, monkeypatch):
    connection = FakeConnection(error=OSError("host=db password=secreta"))
    monkeypatch.setattr(main, "_conectar", lambda: connection)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "db no disponible: OSError"}
    assert "secreta" not in response.text


def health_log(caplog):
    """Nivel y texto de las lineas que escribe app.main."""
    return [
        (record.levelname, record.getMessage())
        for record in caplog.records
        if record.name == "app.main"
    ]


def test_health_logs_the_type_name_but_not_the_message(
    client, monkeypatch, caplog
):
    connection = FakeConnection(error=OSError("host=db password=secreta"))
    monkeypatch.setattr(main, "_conectar", lambda: connection)
    client.get("/health")
    assert health_log(caplog) == [("ERROR", "db no disponible: OSError")]
    assert "secreta" not in caplog.text


def test_health_logs_which_variable_is_missing(client, monkeypatch, caplog):
    # Sin falso: el _conectar real falla al leer la primera variable, antes
    # de intentar ninguna conexion.
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    response = client.get("/health")
    assert response.json() == {
        "detail": "db no disponible: ErrorConfiguracion"
    }
    assert health_log(caplog) == [
        (
            "ERROR",
            "db no disponible: ErrorConfiguracion: "
            "falta la variable de entorno POSTGRES_HOST",
        )
    ]
