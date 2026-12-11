"""Pruebas de api/retrieve.py: POST /retrieve con un recuperador falso."""

import logging

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from fastapi.exceptions import RequestValidationError

from app import main as main_module
from app.api import retrieve as retrieve_module
from app.api.validation import register_handlers, validation_error_handler
from app.core.embeddings import ErrorEmbeddings
from app.core.pgvector_retriever import PgvectorRetriever
from app.core.retrieval import (
    Evidence,
    EvidenceRetriever,
    MetadataFilter,
    RetrievalError,
)

MAX_K = retrieve_module.MAX_K
MAX_QUERY_LENGTH = retrieve_module.MAX_QUERY_LENGTH


class FakeRetriever(EvidenceRetriever):
    """Recuperador falso: guarda las llamadas y devuelve lo que se le da."""

    def __init__(self, evidences=None, error=None):
        self.evidences = evidences if evidences is not None else []
        self.error = error
        self.calls = []

    def retrieve(self, query, filter, k):
        self.calls.append((query, filter, k))
        if self.error is not None:
            raise self.error
        return self.evidences


def make_evidence(n=1, relevance=0.8):
    return Evidence(
        source_id=f"hogar-{n}",
        relevance=relevance,
        content_hash=f"hash{n}",
        metadata={"ramo": "hogar"},
        title=f"Titulo {n}",
        text=f"Texto {n}.",
    )


def body(**changes):
    """Cuerpo valido de POST /retrieve; `changes` sustituye campos."""
    data = {"consulta": "rotura de tuberia", "ramo": "hogar"}
    data.update(changes)
    return data


@pytest.fixture(autouse=True)
def clear_retriever_cache():
    # _crear_recuperador usa lru_cache: sin limpiarla, un recuperador creado
    # en una prueba pasaria a la siguiente.
    retrieve_module._crear_recuperador.cache_clear()
    yield
    retrieve_module._crear_recuperador.cache_clear()


@pytest.fixture
def fake():
    return FakeRetriever()


@pytest.fixture
def client(fake):
    """Aplicacion minima con solo el router y el recuperador falso."""
    app = FastAPI()
    register_handlers(app)
    app.include_router(retrieve_module.router)
    app.dependency_overrides[retrieve_module.get_retriever] = lambda: fake
    return TestClient(app)


@pytest.fixture
def bare_client():
    """Aplicacion minima sin sustituir el recuperador."""
    app = FastAPI()
    register_handlers(app)
    app.include_router(retrieve_module.router)
    return TestClient(app)


# --- Respuesta correcta --------------------------------------------------


def test_it_returns_the_evidences_in_the_order_given(client, fake):
    fake.evidences = [make_evidence(1, 0.9), make_evidence(2, 0.5)]
    response = client.post("/retrieve", json=body())
    assert response.status_code == 200
    data = response.json()
    assert data["consulta"] == "rotura de tuberia"
    assert data["k"] == 6
    assert data["filtro_aplicado"] == {
        "campo": "ramo",
        "valores": ["hogar", "comun"],
    }
    assert [e["source_id"] for e in data["evidencias"]] == [
        "hogar-1",
        "hogar-2",
    ]
    assert data["evidencias"][0] == {
        "source_id": "hogar-1",
        "relevancia": 0.9,
        "supera_umbral": None,
        "hash_contenido": "hash1",
        "metadatos": {"ramo": "hogar"},
        "titulo": "Titulo 1",
        "texto": "Texto 1.",
    }


def test_the_response_has_the_threshold_fields(client):
    data = client.post("/retrieve", json=body()).json()
    assert "umbral_aplicado" in data
    assert "abstencion" in data


def test_no_evidences_is_a_200_and_not_an_error(client, fake):
    fake.evidences = []
    response = client.post("/retrieve", json=body())
    assert response.status_code == 200
    assert response.json()["evidencias"] == []


def test_the_retriever_gets_the_untouched_query_the_filter_and_k(
    client, fake
):
    query = "  agua en el techo  "
    response = client.post(
        "/retrieve", json=body(consulta=query, ramo="auto", k=3)
    )
    assert response.status_code == 200
    assert response.json()["consulta"] == query
    assert fake.calls == [
        (query, MetadataFilter("ramo", ("auto", "comun")), 3)
    ]


def test_k_defaults_to_6(client, fake):
    client.post("/retrieve", json=body())
    assert fake.calls[0][2] == 6


@pytest.mark.parametrize("k", [1, MAX_K])
def test_the_limits_of_k_are_accepted(client, fake, k):
    assert client.post("/retrieve", json=body(k=k)).status_code == 200
    assert fake.calls[0][2] == k


def test_a_query_of_the_maximum_length_is_accepted(client):
    query = "x" * MAX_QUERY_LENGTH
    response = client.post("/retrieve", json=body(consulta=query))
    assert response.status_code == 200


def test_only_post_is_allowed(client):
    assert client.get("/retrieve").status_code == 405


# --- Peticiones invalidas (422) ------------------------------------------

INVALID_BODIES = [
    pytest.param(
        body(consulta="   "), "value_error", ["body", "consulta"],
        id="blank query",
    ),
    pytest.param(
        body(consulta=""), "value_error", ["body", "consulta"],
        id="empty query",
    ),
    pytest.param(
        body(consulta="x" * (MAX_QUERY_LENGTH + 1)),
        "string_too_long", ["body", "consulta"],
        id="query too long",
    ),
    pytest.param(
        body(consulta=5), "string_type", ["body", "consulta"],
        id="query not text",
    ),
    pytest.param(
        body(ramo="moto"), "value_error", ["body", "ramo"],
        id="unknown ramo",
    ),
    pytest.param(
        body(ramo="comun"), "value_error", ["body", "ramo"],
        id="comun is not a policy ramo",
    ),
    pytest.param(
        body(ramo="Hogar"), "value_error", ["body", "ramo"],
        id="ramo with capital",
    ),
    pytest.param(
        body(k=0), "greater_than_equal", ["body", "k"], id="k below 1",
    ),
    pytest.param(
        body(k=MAX_K + 1), "less_than_equal", ["body", "k"],
        id="k above the maximum",
    ),
    pytest.param(
        body(k="6"), "int_type", ["body", "k"], id="k as text",
    ),
    pytest.param(
        body(k=True), "int_type", ["body", "k"], id="k as boolean",
    ),
    pytest.param(
        body(k=6.5), "int_type", ["body", "k"], id="k as decimal",
    ),
    pytest.param(
        {**body(), "K": 3}, "extra_forbidden", ["body", "K"],
        id="unknown field",
    ),
    pytest.param(
        {"ramo": "hogar"}, "missing", ["body", "consulta"],
        id="missing query",
    ),
    pytest.param(
        {"consulta": "agua"}, "missing", ["body", "ramo"],
        id="missing ramo",
    ),
]


@pytest.mark.parametrize("payload, error_type, loc", INVALID_BODIES)
def test_an_invalid_request_returns_422_with_type_and_location(
    client, fake, payload, error_type, loc
):
    response = client.post("/retrieve", json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    assert (detail[0]["type"], detail[0]["loc"]) == (error_type, loc)
    # Una peticion invalida no llega al recuperador (no cuesta embeddings).
    assert fake.calls == []


def test_a_body_that_is_not_json_returns_422(client, fake):
    response = client.post(
        "/retrieve",
        content="{no es json",
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "json_invalid"
    assert fake.calls == []


@pytest.mark.parametrize("payload, error_type, loc", INVALID_BODIES)
def test_a_422_error_has_only_type_loc_and_msg(
    client, payload, error_type, loc
):
    response = client.post("/retrieve", json=payload)
    assert response.status_code == 422
    for error in response.json()["detail"]:
        assert set(error) == {"type", "loc", "msg"}


def test_a_422_does_not_return_the_text_of_a_long_query(client):
    marker = "12345678Z"
    query = "x" * MAX_QUERY_LENGTH + marker
    response = client.post("/retrieve", json=body(consulta=query))
    assert response.status_code == 422
    assert marker not in response.text
    assert len(response.text) < 500


def test_a_422_does_not_return_the_value_of_an_unknown_field(client):
    response = client.post("/retrieve", json={**body(), "K": "12345678Z"})
    assert response.status_code == 422
    assert "12345678Z" not in response.text
    assert response.json()["detail"][0]["loc"] == ["body", "K"]


def test_a_422_does_not_return_the_text_of_a_long_ramo(client):
    marker = "12345678Z"
    response = client.post("/retrieve", json=body(ramo="x" * 3000 + marker))
    assert response.status_code == 422
    assert marker not in response.text
    assert len(response.text) < 500


def test_a_422_for_an_unknown_ramo_names_the_valid_ramos(client):
    marker = "12345678Z"
    response = client.post("/retrieve", json=body(ramo=marker))
    assert response.status_code == 422
    assert marker not in response.text
    message = response.json()["detail"][0]["msg"]
    assert "hogar" in message and "auto" in message


def test_a_body_that_is_not_json_has_only_type_loc_and_msg(client):
    response = client.post(
        "/retrieve",
        content="{no es json",
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert [set(error) for error in errors] == [{"type", "loc", "msg"}]


def test_the_real_app_registers_the_422_handler():
    handlers = main_module.app.exception_handlers
    assert handlers[RequestValidationError] is validation_error_handler


# --- Recuperacion no disponible (503) ------------------------------------

RETRIEVER_ERRORS = [
    pytest.param(RetrievalError("detalle interno"), id="RetrievalError"),
    pytest.param(ErrorEmbeddings("detalle interno"), id="ErrorEmbeddings"),
]


@pytest.mark.parametrize("error", RETRIEVER_ERRORS)
def test_a_retriever_failure_returns_503_with_only_the_type_name(
    client, fake, error
):
    fake.error = error
    response = client.post("/retrieve", json=body())
    assert response.status_code == 503
    assert response.json() == {
        "detail": f"recuperacion no disponible: {type(error).__name__}"
    }
    assert "detalle interno" not in response.text


# --- Registro (log) ------------------------------------------------------


def test_the_log_has_the_query_length_but_not_its_text(client, caplog):
    query = "mi DNI es 12345678Z y se me rompio la tuberia"
    with caplog.at_level(logging.INFO, logger="app.api.retrieve"):
        client.post("/retrieve", json=body(consulta=query))
    assert f"consulta_len={len(query)}" in caplog.text
    assert query not in caplog.text
    assert "12345678Z" not in caplog.text


def test_the_error_log_does_not_have_the_query_text(client, fake, caplog):
    query = "mi DNI es 12345678Z y se me rompio la tuberia"
    fake.error = RetrievalError("fallo de la base")
    with caplog.at_level(logging.INFO, logger="app.api.retrieve"):
        client.post("/retrieve", json=body(consulta=query))
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert "12345678Z" not in caplog.text


CLAVE_FALSA = "clave-falsa-de-prueba"


def _error_con_clave_en_la_causa():
    """ErrorEmbeddings cuya causa encadenada lleva una clave falsa."""
    causa = RuntimeError(f"Incorrect API key provided: {CLAVE_FALSA}")
    error = ErrorEmbeddings("fallo del proveedor (AuthenticationError)")
    error.__cause__ = causa
    return error


def test_the_error_log_has_no_provider_message(client, fake, caplog):
    fake.error = _error_con_clave_en_la_causa()
    with caplog.at_level(logging.INFO, logger="app.api.retrieve"):
        response = client.post("/retrieve", json=body())
    assert response.status_code == 503
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert CLAVE_FALSA not in caplog.text
    assert "Traceback" not in caplog.text


def test_the_error_log_has_the_type_names(client, fake, caplog):
    fake.error = _error_con_clave_en_la_causa()
    with caplog.at_level(logging.INFO, logger="app.api.retrieve"):
        client.post("/retrieve", json=body())
    assert "ErrorEmbeddings" in caplog.text
    assert "causa: RuntimeError" in caplog.text


def test_the_error_log_says_when_there_is_no_cause(client, fake, caplog):
    fake.error = RetrievalError("fallo de la base")
    with caplog.at_level(logging.INFO, logger="app.api.retrieve"):
        client.post("/retrieve", json=body())
    assert "RetrievalError" in caplog.text
    assert "causa: ninguna" in caplog.text


# --- get_retriever -------------------------------------------------------


@pytest.mark.parametrize("key", [None, "", "   "], ids=repr)
def test_without_an_api_key_get_retriever_gives_503(monkeypatch, key):
    if key is None:
        monkeypatch.delenv("LLM_API_KEY", raising=False)
    else:
        monkeypatch.setenv("LLM_API_KEY", key)
    with pytest.raises(HTTPException) as info:
        retrieve_module.get_retriever()
    assert info.value.status_code == 503
    assert info.value.detail == "recuperacion no disponible: ErrorEmbeddings"


def test_without_an_api_key_the_endpoint_returns_503(bare_client, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    response = bare_client.post("/retrieve", json=body())
    assert response.status_code == 503
    assert response.json() == {
        "detail": "recuperacion no disponible: ErrorEmbeddings"
    }


def test_an_invalid_body_without_an_api_key_still_gives_503(
    bare_client, monkeypatch
):
    # FastAPI resuelve la dependencia antes de validar el cuerpo (ADR-004,
    # D5): un servicio caido es un 503 aunque el cuerpo sea invalido.
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    response = bare_client.post("/retrieve", json=body(k=0))
    assert response.status_code == 503
    assert response.json() == {
        "detail": "recuperacion no disponible: ErrorEmbeddings"
    }


def test_with_an_api_key_get_retriever_builds_one_and_reuses_it(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "clave-falsa-de-prueba")
    first = retrieve_module.get_retriever()
    assert isinstance(first, PgvectorRetriever)
    assert retrieve_module.get_retriever() is first


def test_a_failure_is_not_cached(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(HTTPException):
        retrieve_module.get_retriever()
    monkeypatch.setenv("LLM_API_KEY", "clave-falsa-de-prueba")
    assert isinstance(retrieve_module.get_retriever(), PgvectorRetriever)
