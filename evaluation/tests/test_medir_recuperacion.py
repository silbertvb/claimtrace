"""Pruebas de llamar_retrieve y comprobar_respuesta."""

import http.client
import io
import json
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


class AnsweringOpener:
    """Abridor falso que responde bytes y apunta lo que se le pide."""

    def __init__(self, body):
        self._body = body
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return io.BytesIO(self._body)


def answer(monkeypatch, body):
    """Sustituye la red por una respuesta fija."""
    opener = AnsweringOpener(body)
    monkeypatch.setattr(
        medir.urllib.request, "build_opener", lambda *args: opener
    )
    return opener


GOOD = {"consulta": "da\u00f1o", "evidencias": []}


def call():
    return medir.llamar_retrieve("da\u00f1o", "hogar", 3, url=URL, timeout=7)


# La peticion lleva la consulta, el ramo y el k pedidos: otra cosa mediria
# una busqueda distinta.
def test_the_request_carries_the_query_the_branch_and_k(monkeypatch):
    opener = answer(monkeypatch, json.dumps(GOOD).encode("utf-8"))
    call()
    assert opener.request.full_url == URL
    assert opener.request.get_method() == "POST"
    assert opener.request.get_header("Content-type") == "application/json"
    assert json.loads(opener.request.data) == {
        "consulta": "da\u00f1o", "ramo": "hogar", "k": 3,
    }
    assert opener.timeout == 7


def test_a_good_answer_returns_the_data_and_the_latency(monkeypatch):
    answer(monkeypatch, json.dumps(GOOD).encode("utf-8"))
    ticks = iter([10.0, 10.25])
    monkeypatch.setattr(medir.time, "perf_counter", lambda: next(ticks))
    assert call() == (GOOD, 250.0)


# La API es local: un proxy del sistema daria fallos ajenos a ClaimTrace.
def test_the_system_proxies_are_ignored(monkeypatch):
    handlers = []

    def build_opener(*args):
        handlers.extend(args)
        return AnsweringOpener(json.dumps(GOOD).encode("utf-8"))

    monkeypatch.setattr(medir.urllib.request, "build_opener", build_opener)
    call()
    assert [h.proxies for h in handlers] == [{}]


def http_error(code, detail):
    return urllib.error.HTTPError(URL, code, "x", {}, io.BytesIO(detail))


# El codigo y el detalle dicen por que ha fallado; el detalle se recorta.
@pytest.mark.parametrize(
    "detail, shown",
    [
        (b'{"detail": "no disponible"}', '{"detail": "no disponible"}'),
        (b"a" * 300 + b"b", "a" * 300),
        (b"\xff", "\ufffd"),
    ],
    ids=["short", "long", "not-utf8"],
)
def test_an_http_error_shows_the_code_and_the_detail(
    monkeypatch, detail, shown
):
    opener = FakeOpener(http_error(503, detail), "open")
    monkeypatch.setattr(
        medir.urllib.request, "build_opener", lambda *args: opener
    )
    with pytest.raises(medir.MedicionError) as info:
        call()
    assert str(info.value) == f"/retrieve respondio 503: {shown}"


@pytest.mark.parametrize(
    "body", [b"<html>", b"", b"\xff"], ids=["html", "empty", "not-utf8"]
)
def test_an_answer_that_is_not_json_is_a_measurement_error(monkeypatch, body):
    answer(monkeypatch, body)
    with pytest.raises(medir.MedicionError) as info:
        call()
    assert str(info.value).startswith("La respuesta no es JSON: ")


NO_LIST = "la respuesta no trae una lista de evidencias"
OTHER_QUERY = "la consulta de la respuesta no coincide"


# Sin lista de evidencias o con otra consulta, lo que se mediria no es la
# respuesta a este caso.
@pytest.mark.parametrize(
    "data, problem",
    [
        ([], NO_LIST),
        ("texto", NO_LIST),
        ({"consulta": "c"}, NO_LIST),
        ({"consulta": "c", "evidencias": {}}, NO_LIST),
        ({"consulta": "c ", "evidencias": []}, OTHER_QUERY),
        ({"evidencias": []}, OTHER_QUERY),
    ],
    ids=["list", "text", "missing", "object", "altered", "no-query"],
)
def test_an_answer_with_a_bad_shape_is_rejected(data, problem):
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_respuesta(data, "c")
    assert str(info.value) == problem


def test_the_call_checks_the_answer(monkeypatch):
    answer(monkeypatch, b'{"consulta": "otra", "evidencias": []}')
    with pytest.raises(medir.MedicionError) as info:
        call()
    assert str(info.value) == OTHER_QUERY


# La URL mal escrita falla al montar la peticion, antes de llamar.
def test_a_url_without_a_scheme_is_a_measurement_error():
    with pytest.raises(medir.MedicionError) as info:
        medir.llamar_retrieve("consulta", "hogar", 3, url="127.0.0.1/retrieve")
    assert str(info.value).startswith(
        "No se puede llamar a 127.0.0.1/retrieve: "
    )
    assert isinstance(info.value.__cause__, ValueError)


class BrokenBody(io.BytesIO):
    """Cuerpo de error HTTP cuya lectura falla."""

    def __init__(self, error):
        super().__init__()
        self._error = error

    def read(self, *args):
        raise self._error


# Aunque el detalle no se pueda leer, el codigo dice por que ha fallado.
@pytest.mark.parametrize(
    "failure",
    [http.client.IncompleteRead(b"par"), ConnectionResetError("reset")],
    ids=["cut", "reset"],
)
def test_an_http_error_with_an_unreadable_detail_keeps_the_code(
    monkeypatch, failure
):
    error = urllib.error.HTTPError(URL, 503, "x", {}, BrokenBody(failure))
    opener = FakeOpener(error, "open")
    monkeypatch.setattr(
        medir.urllib.request, "build_opener", lambda *args: opener
    )
    with pytest.raises(medir.MedicionError) as info:
        call()
    assert str(info.value) == (
        f"/retrieve respondio 503: (no se pudo leer el detalle: {failure})"
    )
    assert info.value.__cause__ is error


def test_the_sources_keep_the_order_of_relevance():
    data = {"evidencias": [{"source_id": "CL-2"}, {"source_id": "CL-1"}]}
    assert medir.fuentes_devueltas(data) == ["CL-2", "CL-1"]


@pytest.mark.parametrize(
    "evidence",
    [{}, 1, None, "texto", [1]],
    ids=["missing", "number", "null", "text", "list"],
)
def test_an_evidence_without_source_id_is_rejected(evidence):
    with pytest.raises(medir.MedicionError) as info:
        medir.fuentes_devueltas({"evidencias": [evidence]})
    assert str(info.value) == "una evidencia no tiene source_id"


# Un identificador que no es texto contaria como clausula no recuperada o
# romperia el resumen despues de hacer todas las llamadas.
@pytest.mark.parametrize(
    "source",
    [5, None, ["CL-1"], "", "   "],
    ids=["number", "null", "list", "empty", "blank"],
)
def test_a_source_id_that_is_not_a_text_is_rejected(source):
    data = {"evidencias": [{"source_id": "CL-1"}, {"source_id": source}]}
    with pytest.raises(medir.MedicionError) as info:
        medir.fuentes_devueltas(data)
    assert str(info.value) == (
        "el source_id de una evidencia debe ser un texto no vacio"
    )


# Resultado de cada caso. /retrieve devuelve siempre las k mejores: no traer
# ninguna es una averia y daria un recall 0 que parece culpa de la busqueda.
RECORD = {
    "claim_id": "CLM-1",
    "ramo": "hogar",
    "estrato": "rutina",
    "consulta": "c",
    "esperadas": ["CL-1"],
}


def consult(monkeypatch, evidences):
    """Consulta RECORD con una respuesta fija de /retrieve."""
    data = {
        "consulta": "c",
        "filtro_aplicado": {"campo": "ramo", "valores": ["hogar", "comun"]},
        "evidencias": evidences,
    }
    monkeypatch.setattr(
        medir, "llamar_retrieve", lambda *args, **kwargs: (data, 1.0)
    )
    return medir.consultar_caso(RECORD)


def test_a_case_with_evidences_is_recorded(monkeypatch):
    evidence = {"source_id": "CL-1", "metadatos": {"ramo": "hogar"}}
    result = consult(monkeypatch, [evidence])
    assert [e["source_id"] for e in result["evidencias"]] == ["CL-1"]
    assert result["incumplimientos_filtro"] == []


def test_a_case_without_evidences_stops_the_measurement(monkeypatch):
    with pytest.raises(medir.MedicionError) as info:
        consult(monkeypatch, [])
    assert str(info.value) == "/retrieve no ha devuelto ninguna evidencia"


# Filtro de ramo: un ramo de mas es un incumplimiento que se anota; una
# respuesta mal formada no se puede juzgar y detiene la medicion.
HOGAR = {"campo": "ramo", "valores": ["hogar", "comun"]}
BAD_FILTER = "filtro_aplicado no tiene la forma esperada"
BAD_METADATA = "los metadatos de una evidencia no tienen la forma esperada"


def check_filter(filtro, metadata):
    """Comprueba el filtro de una respuesta de hogar con una evidencia."""
    data = {
        "filtro_aplicado": filtro,
        "evidencias": [{"source_id": "CL-1", "metadatos": metadata}],
    }
    return medir.incumplimientos_filtro(data, "hogar")


@pytest.mark.parametrize("branch", ["hogar", "comun"])
def test_an_evidence_inside_the_filter_has_no_problems(branch):
    assert check_filter(HOGAR, {"ramo": branch}) == []


def test_an_evidence_outside_the_filter_is_reported():
    assert check_filter(HOGAR, {"ramo": "auto"}) == [
        "CL-1: ramo 'auto' fuera del filtro"
    ]


def test_an_unexpected_filter_is_reported():
    filtro = {"campo": "ramo", "valores": ["auto", "comun"]}
    assert check_filter(filtro, {"ramo": "hogar"}) == [
        f"filtro_aplicado inesperado: {filtro}"
    ]


@pytest.mark.parametrize(
    "filtro",
    [
        "texto",
        [1],
        {"campo": "ramo", "valores": 5},
        {"campo": "ramo", "valores": "hogar"},
        {"campo": "ramo", "valores": [["hogar"]]},
        None,
        "",
        [],
        {"campo": "ramo", "valores": None},
        {"campo": "ramo", "valores": ""},
        {"campo": "ramo", "valores": 0},
        {"campo": "ramo"},
        {"campo": 5, "valores": ["hogar", "comun"]},
    ],
    ids=[
        "text", "list", "number-values", "text-values", "nested-values",
        "null", "empty-text", "empty-list", "null-values",
        "empty-text-values", "zero-values", "no-values", "number-field",
    ],
)
def test_a_malformed_filter_is_rejected(filtro):
    with pytest.raises(medir.MedicionError) as info:
        check_filter(filtro, {"ramo": "hogar"})
    assert str(info.value) == BAD_FILTER


@pytest.mark.parametrize(
    "metadata",
    ["texto", [1], {"ramo": ["hogar"]}, None, "", [], 0, {"ramo": None}],
    ids=[
        "text", "list", "list-branch", "null", "empty-text", "empty-list",
        "zero", "null-branch",
    ],
)
def test_malformed_metadata_is_rejected(metadata):
    with pytest.raises(medir.MedicionError) as info:
        check_filter(HOGAR, metadata)
    assert str(info.value) == BAD_METADATA


def test_a_case_with_malformed_metadata_is_a_measurement_error(monkeypatch):
    evidence = {"source_id": "CL-1", "metadatos": "texto"}
    with pytest.raises(medir.MedicionError) as info:
        consult(monkeypatch, [evidence])
    assert str(info.value) == BAD_METADATA


def test_a_response_without_filter_is_rejected():
    data = {"evidencias": []}
    with pytest.raises(medir.MedicionError) as info:
        medir.incumplimientos_filtro(data, "hogar")
    assert str(info.value) == BAD_FILTER


def test_an_evidence_without_metadata_is_rejected():
    data = {"filtro_aplicado": HOGAR, "evidencias": [{"source_id": "CL-1"}]}
    with pytest.raises(medir.MedicionError) as info:
        medir.incumplimientos_filtro(data, "hogar")
    assert str(info.value) == BAD_METADATA


def test_an_empty_list_of_values_is_reported():
    filtro = {"campo": "ramo", "valores": []}
    assert check_filter(filtro, {"ramo": "hogar"}) == [
        f"filtro_aplicado inesperado: {filtro}"
    ]


def test_metadata_without_branch_is_reported():
    assert check_filter(HOGAR, {}) == ["CL-1: ramo None fuera del filtro"]
