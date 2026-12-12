"""Pruebas de `PgvectorRetriever` sin base de datos ni red."""

import psycopg
import pytest

from app.core import db
from app.core import pgvector_retriever as module
from app.core.embeddings import ErrorEmbeddings
from app.core.pgvector import vector_to_text
from app.core.pgvector_retriever import PgvectorRetriever
from app.core.retrieval import MetadataFilter, RetrievalError

MODEL = ("fake-model", 2)
FILTER = MetadataFilter("ramo", ("hogar", "comun"))


class FakeProvider:
    """Proveedor de embeddings que no llama a nadie."""

    modelo, dimensiones = MODEL

    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def embed(self, texts):
        self.calls.append(texts)
        if self.error is not None:
            raise self.error
        return [[0.1, 0.2] for _ in texts]


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class FakeConnection:
    """Conexion falsa: anota las consultas y devuelve las filas dadas."""

    def __init__(self, rows=(), indexed=(MODEL,), error=None):
        self.rows = list(rows)
        self.indexed = list(indexed)
        self.error = error
        self.executed = []
        self.opened = 0
        self.closed = False

    def __call__(self):
        self.opened += 1
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.closed = True
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self.error is not None:
            raise self.error
        if sql == module._MODELOS:
            return FakeResult(self.indexed)
        return FakeResult(self.rows)


def make_row(n=1, relevance=0.8):
    return (
        f"hogar-{n}",
        relevance,
        f"hash{n}",
        {"ramo": "hogar"},
        f"Titulo {n}",
        f"Texto {n}.",
    )


def retrieve(connection, provider=None, query="agua", filter=FILTER, k=3):
    provider = provider or FakeProvider()
    retriever = PgvectorRetriever(provider, connect=connection)
    return retriever.retrieve(query, filter, k)


def test_a_missing_configuration_becomes_a_retrieval_error():
    def conectar():
        raise db.ErrorConfiguracion(
            "falta la variable de entorno POSTGRES_HOST"
        )

    with pytest.raises(RetrievalError) as info:
        retrieve(conectar)
    assert "POSTGRES_HOST" in str(info.value)
    assert isinstance(info.value.__cause__, db.ErrorConfiguracion)


# --- Entradas invalidas: ni embedding de pago ni conexion ----------------


@pytest.mark.parametrize(
    "changes",
    [
        {"query": ""},
        {"query": "   "},
        {"query": None},
        {"query": 5},
        {"k": 0},
        {"k": -1},
        {"k": True},
        {"k": 1.5},
        {"k": "3"},
        {"k": None},
        {"filter": None},
        {"filter": "hogar"},
        {"filter": ("hogar",)},
    ],
    ids=repr,
)
def test_an_invalid_input_costs_nothing(changes):
    provider = FakeProvider()
    connection = FakeConnection()
    with pytest.raises(RetrievalError):
        retrieve(connection, provider, **changes)
    assert provider.calls == []
    assert connection.opened == 0


# --- Busqueda ------------------------------------------------------------


def test_the_query_is_embedded_without_trimming():
    provider = FakeProvider()
    retrieve(FakeConnection(), provider, query="  agua  ")
    assert provider.calls == [["  agua  "]]


def test_the_search_gets_the_vector_the_filter_and_k_as_parameters():
    connection = FakeConnection()
    retrieve(connection)
    vector = vector_to_text([0.1, 0.2])
    assert connection.executed == [
        (module._MODELOS, None),
        (module._BUSCAR, (vector, "ramo", ["hogar", "comun"], vector, 3)),
    ]


def test_the_rows_become_evidences_in_the_same_order():
    connection = FakeConnection(rows=[make_row(2, 1), make_row(1, 0.5)])
    result = retrieve(connection)
    assert [e.source_id for e in result] == ["hogar-2", "hogar-1"]
    assert isinstance(result[0].relevance, float)
    first = result[0]
    assert first.content_hash == "hash2"
    assert first.metadata == {"ramo": "hogar"}
    assert (first.title, first.text) == ("Titulo 2", "Texto 2.")


def test_no_rows_is_an_empty_list():
    assert retrieve(FakeConnection()) == []


def test_a_row_that_is_not_valid_evidence_is_rejected():
    connection = FakeConnection(rows=[make_row(1, float("nan"))])
    with pytest.raises(RetrievalError):
        retrieve(connection)


def test_the_connection_is_closed_after_searching():
    connection = FakeConnection()
    retrieve(connection)
    assert connection.closed


# --- Modelo de la base ---------------------------------------------------


@pytest.mark.parametrize("indexed", [[MODEL], []], ids=repr)
def test_the_same_model_or_an_empty_table_is_searched(indexed):
    connection = FakeConnection(indexed=indexed)
    retrieve(connection)
    assert len(connection.executed) == 2


@pytest.mark.parametrize(
    "indexed",
    [[("other", 2)], [("fake-model", 3)], [MODEL, ("other", 2)]],
    ids=repr,
)
def test_another_model_or_size_stops_before_searching(indexed):
    connection = FakeConnection(indexed=indexed)
    with pytest.raises(RetrievalError) as info:
        retrieve(connection)
    assert "reindexar" in str(info.value)
    assert len(connection.executed) == 1
    assert connection.closed


# --- Errores -------------------------------------------------------------


@pytest.mark.parametrize("where", ["connect", "execute"])
def test_a_database_error_becomes_a_retrieval_error(where):
    error = psycopg.OperationalError("host=db password=secreta")
    connection = FakeConnection(error=error)

    def fail_to_connect():
        raise error

    connect = fail_to_connect if where == "connect" else connection
    with pytest.raises(RetrievalError) as info:
        retrieve(connect)
    assert "OperationalError" in str(info.value)
    assert "secreta" not in str(info.value)
    assert info.value.__cause__ is error


def test_an_embedding_error_passes_through_without_connecting():
    provider = FakeProvider(error=ErrorEmbeddings("fallo"))
    connection = FakeConnection()
    with pytest.raises(ErrorEmbeddings):
        retrieve(connection, provider)
    assert connection.opened == 0


def test_the_search_filters_by_the_metadata_field():
    # La conexion falsa no ejecuta el SQL, asi que el filtro se comprueba
    # en el texto de la consulta. Contra Postgres se comprueba aparte.
    where = "WHERE metadatos ->> %s::text = ANY(%s::text[])"
    assert where in module._BUSCAR
