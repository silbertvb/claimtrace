"""Acceso a Postgres: único punto por el que la API abre conexiones (ADR-004, D4)."""
import os

import psycopg


class ErrorConfiguracion(Exception):
    """Falta una variable de entorno de la conexion a Postgres."""


def _variable(nombre: str) -> str:
    """Valor de una variable de entorno; si falta, un error que la nombra.

    El error lleva el nombre de la variable y nunca su valor.
    """
    try:
        return os.environ[nombre]
    except KeyError:
        raise ErrorConfiguracion(
            f"falta la variable de entorno {nombre}"
        ) from None


def _conectar(autocommit: bool = False) -> psycopg.Connection:
    """Abre una conexión a Postgres con las variables de entorno.

    Parámetros:
        autocommit: si es True, cada sentencia se confirma sola y las
        transacciones solo existen dentro de `conn.transaction()`.
        Por defecto False, que es el comportamiento que usa /health.

    Devuelve:
        Conexión abierta. Quien la llama debe cerrarla.

    Lanza:
        ErrorConfiguracion: si falta alguna de las cinco variables.
    """
    return psycopg.connect(
        host=_variable("POSTGRES_HOST"),
        port=_variable("POSTGRES_PORT"),
        user=_variable("POSTGRES_USER"),
        password=_variable("POSTGRES_PASSWORD"),
        dbname=_variable("POSTGRES_DB"),
        connect_timeout=3,
        autocommit=autocommit,
    )