"""Pruebas de `OpenAIEmbeddings` con un cliente falso, sin red."""

from types import SimpleNamespace

import pytest
from openai import OpenAIError

from app.core import openai_embeddings as module
from app.core.embeddings import ErrorEmbeddings


def item(index, embedding):
    return SimpleNamespace(index=index, embedding=embedding)


def make_provider(monkeypatch, response=None, error=None):
    """Proveedor cuyo cliente devuelve `response` o lanza `error`."""

    def create(**kwargs):
        if error is not None:
            raise error
        return response

    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setenv("LLM_API_KEY", "clave-falsa-de-prueba")
    monkeypatch.setattr(module, "OpenAI", lambda **kwargs: client)
    provider = module.OpenAIEmbeddings()
    provider.dimensiones = 2
    return provider


def test_the_vectors_are_returned_in_the_order_of_the_texts(monkeypatch):
    response = SimpleNamespace(
        data=[item(1, [0.3, 0.4]), item(0, [0.1, 0.2])]
    )
    provider = make_provider(monkeypatch, response)
    assert provider.embed(["a", "b"]) == [[0.1, 0.2], [0.3, 0.4]]


@pytest.mark.parametrize(
    "error",
    [
        OpenAIError("secreta"),
        ValueError("secreta"),
        TypeError("secreta"),
        AttributeError("secreta"),
        RuntimeError("secreta"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_any_failure_of_the_call_becomes_an_embedding_error(
    monkeypatch, error
):
    provider = make_provider(monkeypatch, error=error)
    with pytest.raises(ErrorEmbeddings) as info:
        provider.embed(["a"])
    assert type(error).__name__ in str(info.value)
    assert "secreta" not in str(info.value)
    assert info.value.__cause__ is error


@pytest.mark.parametrize(
    "response",
    [
        SimpleNamespace(data=None),
        "no es una respuesta",
        SimpleNamespace(data=[SimpleNamespace(embedding=[0.1, 0.2])] * 2),
        SimpleNamespace(data=[item(None, [0.1, 0.2]), item(0, [0.1, 0.2])]),
        SimpleNamespace(data=[item(0, [0.1, 0.2]), item(1, None)]),
    ],
    ids=["no data", "text", "no index", "null index", "null vector"],
)
def test_a_malformed_response_becomes_an_embedding_error(
    monkeypatch, response
):
    provider = make_provider(monkeypatch, response)
    with pytest.raises(ErrorEmbeddings) as info:
        provider.embed(["a", "b"])
    assert isinstance(info.value.__cause__, (TypeError, AttributeError))


def record_calls(provider, response=None):
    """Sustituye la llamada al SDK y anota lo que recibe."""
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return response

    provider._cliente.embeddings.create = create
    return calls


@pytest.mark.parametrize("key", [None, "", "   "], ids=repr)
def test_without_an_api_key_there_is_no_provider(monkeypatch, key):
    if key is None:
        monkeypatch.delenv("LLM_API_KEY", raising=False)
    else:
        monkeypatch.setenv("LLM_API_KEY", key)
    with pytest.raises(ErrorEmbeddings) as info:
        module.OpenAIEmbeddings()
    assert "LLM_API_KEY" in str(info.value)


def test_the_client_gets_the_key_the_timeout_and_the_retries(monkeypatch):
    received = {}
    monkeypatch.setenv("LLM_API_KEY", "clave-falsa-de-prueba")
    monkeypatch.setattr(module, "OpenAI", lambda **kw: received.update(kw))
    module.OpenAIEmbeddings()
    assert received == {
        "api_key": "clave-falsa-de-prueba",
        "timeout": 30,
        "max_retries": 4,
    }


@pytest.mark.parametrize(
    "texts",
    [[], [""], ["   "], ["a", ""], [None], [5], ["a", 5]],
    ids=repr,
)
def test_invalid_texts_are_rejected_without_calling(monkeypatch, texts):
    provider = make_provider(monkeypatch)
    calls = record_calls(provider)
    with pytest.raises(ErrorEmbeddings):
        provider.embed(texts)
    assert calls == []


def test_the_model_and_the_untouched_texts_are_sent(monkeypatch):
    provider = make_provider(monkeypatch)
    response = SimpleNamespace(data=[item(0, [0.1, 0.2])])
    calls = record_calls(provider, response)
    provider.embed(["  a  "])
    assert calls == [{"model": "text-embedding-3-small", "input": ["  a  "]}]


@pytest.mark.parametrize(
    "data, message",
    [
        ([item(0, [0.1, 0.2])], "1 vectores para 2 textos"),
        ([item(0, [0.1, 0.2])] * 3, "3 vectores para 2 textos"),
        ([item(0, [0.1, 0.2]), item(0, [0.1, 0.2])], "indices"),
        ([item(1, [0.1, 0.2]), item(2, [0.1, 0.2])], "indices"),
        ([item(0, [0.1, 0.2]), item(1, [0.1])], "dimensiones"),
        ([item(0, [0.1, 0.2]), item(1, [0.1, 0.2, 0.3])], "dimensiones"),
    ],
    ids=["fewer", "more", "repeated", "shifted", "short", "long"],
)
def test_an_inconsistent_response_is_rejected(monkeypatch, data, message):
    provider = make_provider(monkeypatch, SimpleNamespace(data=data))
    with pytest.raises(ErrorEmbeddings) as info:
        provider.embed(["a", "b"])
    assert message in str(info.value)
