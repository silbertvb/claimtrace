"""Pruebas de llamar_retrieve: todo fallo de la llamada es MedicionError."""

import http.client
import urllib.error

import pytest

import medir_recuperacion as medir

URL = "http://127.0.0.1:9/retrieve"


class FakeResponse:
    """Respuesta falsa cuya lectura falla."""

    def __init__(self, error):
        self._error = error

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        raise self._error


class FakeOpener:
    """Abridor falso: el error se lanza al abrir o al leer la respuesta."""

    def __init__(self, error, where):
        self._error = error
        self._where = where

    def open(self, request, timeout):
        if self._where == "open":
            raise self._error
        return FakeResponse(self._error)


# URLError y TimeoutError ya estaban cubiertos: sirven de control.
FAILURES = [
    pytest.param(urllib.error.URLError("sin ruta"), id="URLError"),
    pytest.param(TimeoutError("agotado"), id="TimeoutError"),
    pytest.param(ConnectionResetError("reset"), id="ConnectionResetError"),
    pytest.param(OSError("red caida"), id="OSError"),
    pytest.param(
        http.client.RemoteDisconnected("cerrada"), id="RemoteDisconnected"
    ),
    pytest.param(http.client.IncompleteRead(b"par"), id="IncompleteRead"),
]


@pytest.mark.parametrize("where", ["open", "read"])
@pytest.mark.parametrize("error", FAILURES)
def test_a_failed_call_becomes_a_measurement_error(monkeypatch, error, where):
    opener = FakeOpener(error, where)
    monkeypatch.setattr(
        medir.urllib.request, "build_opener", lambda *args: opener
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.llamar_retrieve("consulta", "hogar", 3, url=URL)
    assert URL in str(info.value)
    assert info.value.__cause__ is error
