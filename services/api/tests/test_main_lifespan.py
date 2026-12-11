"""Pruebas del arranque de la API: lo que sale cuando el lifespan falla."""

import traceback

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.core.embeddings import ErrorEmbeddings

CLAVE_FALSA = "clave-falsa-de-prueba"


def indexar_con_fallo_del_proveedor():
    """Imita al SDK: la causa encadenada lleva un texto con la clave."""
    try:
        raise RuntimeError(f"Incorrect API key provided: {CLAVE_FALSA}")
    except RuntimeError as error:
        raise ErrorEmbeddings(
            "fallo al llamar al proveedor de embeddings (RuntimeError)"
        ) from error


def test_a_provider_failure_at_startup_does_not_show_the_sdk_text(
    monkeypatch,
):
    monkeypatch.setattr(main_module, "aplicar_migraciones", lambda: None)
    monkeypatch.setattr(
        main_module, "indexar_corpus", indexar_con_fallo_del_proveedor
    )
    with pytest.raises((ErrorEmbeddings, RuntimeError)) as info:
        with TestClient(main_module.app):
            pass
    texto = "".join(traceback.format_exception(info.value))
    assert "fallo al llamar al proveedor de embeddings" in texto
    assert CLAVE_FALSA not in texto


def test_the_api_starts_when_migrations_and_indexing_succeed(monkeypatch):
    monkeypatch.setattr(main_module, "aplicar_migraciones", lambda: None)
    monkeypatch.setattr(main_module, "indexar_corpus", lambda: None)
    with TestClient(main_module.app) as client:
        assert client.get("/docs").status_code == 200
