"""Pruebas de core/embeddings.py: contrato del proveedor de embeddings."""

import pytest

from app.core.embeddings import EmbeddingProvider, ErrorEmbeddings

# Los tres miembros que exige el contrato. Con ellos se construyen
# subclases completas o a las que les falta uno.
MEMBERS = {
    "modelo": property(lambda self: "fake-model"),
    "dimensiones": property(lambda self: 3),
    "embed": lambda self, textos: [[0.0] * 3 for _ in textos],
}


def build_provider_class(**members):
    return type("PartialProvider", (EmbeddingProvider,), members)


def test_embedding_error_is_an_exception():
    assert issubclass(ErrorEmbeddings, Exception)


def test_provider_contract_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        EmbeddingProvider()


@pytest.mark.parametrize("missing", MEMBERS)
def test_a_provider_missing_a_member_cannot_be_instantiated(missing):
    members = {n: m for n, m in MEMBERS.items() if n != missing}
    with pytest.raises(TypeError):
        build_provider_class(**members)()


def test_a_complete_provider_can_be_used():
    provider = build_provider_class(**MEMBERS)()
    assert provider.modelo == "fake-model"
    assert provider.dimensiones == 3
    assert provider.embed(["a", "b"]) == [[0.0] * 3, [0.0] * 3]
