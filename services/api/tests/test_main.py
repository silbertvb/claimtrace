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
