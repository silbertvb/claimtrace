"""Pruebas de `core/db.py` sin base de datos: solo la lectura de variables."""

import pytest

from app.core import db

VARIABLES = [
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
]


@pytest.fixture
def entorno(monkeypatch):
    """Las cinco variables, con valores de prueba obviamente falsos."""
    for nombre in VARIABLES:
        monkeypatch.setenv(nombre, "valor-de-prueba")


@pytest.mark.parametrize("nombre", VARIABLES)
def test_a_missing_variable_is_named_in_the_error(
    entorno, monkeypatch, nombre
):
    monkeypatch.delenv(nombre)
    with pytest.raises(db.ErrorConfiguracion) as info:
        db._conectar()
    assert nombre in str(info.value)


def test_the_values_go_to_psycopg_unchanged(entorno, monkeypatch):
    recibido = {}

    def falso(**kwargs):
        recibido.update(kwargs)
        return "conexion"

    monkeypatch.setattr(db.psycopg, "connect", falso)
    assert db._conectar(autocommit=True) == "conexion"
    assert recibido == {
        "host": "valor-de-prueba",
        "port": "valor-de-prueba",
        "user": "valor-de-prueba",
        "password": "valor-de-prueba",
        "dbname": "valor-de-prueba",
        "connect_timeout": 3,
        "autocommit": True,
    }
