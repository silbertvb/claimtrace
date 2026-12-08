"""Pruebas de core/retrieval.py: filtro, evidencia y contrato del
recuperador."""

import math
from dataclasses import FrozenInstanceError

import pytest

from app.core.retrieval import (
    Evidence,
    EvidenceRetriever,
    MetadataFilter,
    RetrievalError,
)


def make_evidence(**changes):
    """Evidencia valida; `changes` sustituye los campos que se indiquen."""
    values = {
        "source_id": "hogar-001",
        "relevance": 0.8,
        "content_hash": "abc123",
        "metadata": {"ramo": "hogar"},
        "title": "Titulo",
        "text": "Texto de la clausula.",
    }
    values.update(changes)
    return Evidence(**values)


def test_retrieval_error_is_an_exception():
    assert issubclass(RetrievalError, Exception)


# --- MetadataFilter ------------------------------------------------------


def test_filter_keeps_its_field_and_values():
    flt = MetadataFilter("ramo", ("hogar", "comun"))
    assert flt.field == "ramo"
    assert flt.values == ("hogar", "comun")


def test_filters_with_the_same_content_are_equal():
    assert MetadataFilter("ramo", ("hogar",)) == MetadataFilter(
        "ramo", ("hogar",)
    )


@pytest.mark.parametrize("field", ["", "  ", None, 3], ids=repr)
def test_filter_rejects_an_invalid_field(field):
    with pytest.raises(RetrievalError):
        MetadataFilter(field, ("hogar",))


@pytest.mark.parametrize(
    "values",
    [
        (),
        ["hogar"],
        "hogar",
        None,
        ("hogar", ""),
        ("hogar", "  "),
        ("hogar", None),
        (1,),
    ],
    ids=repr,
)
def test_filter_rejects_invalid_values(values):
    with pytest.raises(RetrievalError):
        MetadataFilter("ramo", values)


def test_filter_error_names_the_field():
    with pytest.raises(RetrievalError) as info:
        MetadataFilter("ramo", ())
    assert "'ramo'" in str(info.value)


def test_filter_is_immutable():
    flt = MetadataFilter("ramo", ("hogar",))
    with pytest.raises(FrozenInstanceError):
        flt.field = "otro"


# --- Evidence ------------------------------------------------------------

TEXT_FIELDS = ("source_id", "content_hash", "title", "text")


def test_evidence_keeps_its_fields():
    evidence = make_evidence()
    assert evidence.source_id == "hogar-001"
    assert evidence.relevance == 0.8
    assert evidence.content_hash == "abc123"
    assert evidence.metadata == {"ramo": "hogar"}
    assert evidence.title == "Titulo"
    assert evidence.text == "Texto de la clausula."


@pytest.mark.parametrize("field", TEXT_FIELDS)
@pytest.mark.parametrize("value", ["", "  ", None, 5], ids=repr)
def test_evidence_rejects_a_bad_text_field(field, value):
    with pytest.raises(RetrievalError) as info:
        make_evidence(**{field: value})
    assert field in str(info.value)


@pytest.mark.parametrize("relevance", [0, 1, 0.0, 0.5, -0.25], ids=repr)
def test_evidence_accepts_a_finite_number_as_relevance(relevance):
    assert make_evidence(relevance=relevance).relevance == relevance


@pytest.mark.parametrize(
    "relevance",
    [True, False, "0.5", None, math.nan, math.inf, -math.inf],
    ids=repr,
)
def test_evidence_rejects_a_relevance_that_is_not_a_finite_number(relevance):
    with pytest.raises(RetrievalError) as info:
        make_evidence(relevance=relevance)
    assert "relevance" in str(info.value)


@pytest.mark.parametrize(
    "metadata", [None, [], "ramo", ("ramo", "hogar")], ids=repr
)
def test_evidence_rejects_metadata_that_is_not_a_dict(metadata):
    with pytest.raises(RetrievalError):
        make_evidence(metadata=metadata)


def test_evidence_is_immutable():
    evidence = make_evidence()
    with pytest.raises(FrozenInstanceError):
        evidence.relevance = 0.1


# --- EvidenceRetriever ---------------------------------------------------


class _FixedRetriever(EvidenceRetriever):
    """Recuperador minimo: devuelve siempre la misma evidencia."""

    def retrieve(self, query, filter, k):
        return [make_evidence()]


class _WithoutRetrieve(EvidenceRetriever):
    pass


def test_retriever_contract_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        EvidenceRetriever()


def test_a_subclass_without_retrieve_cannot_be_instantiated():
    with pytest.raises(TypeError):
        _WithoutRetrieve()


def test_a_subclass_with_retrieve_can_be_used():
    flt = MetadataFilter("ramo", ("hogar", "comun"))
    result = _FixedRetriever().retrieve("rotura de tuberia", flt, 6)
    assert result == [make_evidence()]
