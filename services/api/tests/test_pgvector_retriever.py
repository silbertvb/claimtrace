"""Pruebas de `PgvectorRetriever` sin base de datos ni red."""

import pytest

from app.core import db
from app.core.pgvector_retriever import PgvectorRetriever
from app.core.retrieval import MetadataFilter, RetrievalError


class FakeProvider:
    """Proveedor de embeddings que no llama a nadie."""

    def embed(self, texts):
        return [[0.1, 0.2] for _ in texts]


def test_a_missing_configuration_becomes_a_retrieval_error():
    def conectar():
        raise db.ErrorConfiguracion(
            "falta la variable de entorno POSTGRES_HOST"
        )

    retriever = PgvectorRetriever(FakeProvider(), connect=conectar)
    with pytest.raises(RetrievalError) as info:
        retriever.retrieve(
            "agua", MetadataFilter("ramo", ("hogar", "comun")), 3
        )
    assert "POSTGRES_HOST" in str(info.value)
    assert isinstance(info.value.__cause__, db.ErrorConfiguracion)
