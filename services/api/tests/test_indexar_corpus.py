"""Tests de indexar_corpus(): une el corpus, el proveedor y la conexion."""
import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.seguros import indexador
from app.seguros.clausulas import Clausula, ErrorClausulas
from app.seguros.indexador import ErrorIndexacion, indexar_corpus

CLAUSULA = {
    "clause_id": "VRG-CG-HOG-1.1",
    "documento": "cg_hogar",
    "ramo": "hogar",
    "titulo": "Titulo",
    "texto": "Texto",
}


@pytest.fixture
def entorno(monkeypatch, tmp_path):
    """Falsea las tres dependencias y apunta DATA_DIR a un corpus valido.

    Los parches van por la ruta donde viven los nombres (D17.19):
    indexar_corpus los importa al ejecutarse, asi que cogen el falso.
    """
    (tmp_path / "clausulas.json").write_text(
        json.dumps([CLAUSULA]), encoding="utf-8"
    )
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    registro = []
    proveedor = object()
    conexion = object()

    def crear_proveedor():
        registro.append(("crear-proveedor",))
        return proveedor

    @contextmanager
    def conectar(autocommit=False):
        registro.append(("conectar", autocommit))
        try:
            yield conexion
        finally:
            registro.append(("cerrar",))

    def indexar_falso(clausulas, prov, conn, permitir_borrados):
        registro.append(("indexar", clausulas, prov, conn, permitir_borrados))

    monkeypatch.setattr("app.core.db._conectar", conectar)
    monkeypatch.setattr(
        "app.core.openai_embeddings.OpenAIEmbeddings", crear_proveedor
    )
    monkeypatch.setattr(indexador, "indexar", indexar_falso)
    return SimpleNamespace(
        registro=registro, proveedor=proveedor, conexion=conexion,
        directorio=tmp_path,
    )


def test_passes_corpus_provider_and_autocommit_connection_to_indexar(entorno):
    indexar_corpus()
    assert entorno.registro == [
        ("crear-proveedor",),
        ("conectar", True),
        ("indexar", [Clausula(**CLAUSULA)], entorno.proveedor,
         entorno.conexion, False),
        ("cerrar",),
    ]


@pytest.mark.parametrize("permitir", [False, True])
def test_forwards_the_permission_to_delete(entorno, permitir):
    indexar_corpus(permitir)
    indexar_llamada = [e for e in entorno.registro if e[0] == "indexar"][0]
    assert indexar_llamada[4] is permitir


@pytest.mark.parametrize("valor", [None, ""], ids=["sin-variable", "vacia"])
def test_missing_data_dir_stops_before_anything_is_created(
    entorno, monkeypatch, valor
):
    if valor is None:
        monkeypatch.delenv("DATA_DIR")
    else:
        monkeypatch.setenv("DATA_DIR", valor)
    with pytest.raises(ErrorIndexacion, match="DATA_DIR"):
        indexar_corpus()
    assert entorno.registro == []


def test_invalid_corpus_stops_before_the_provider_and_the_connection(entorno):
    (entorno.directorio / "clausulas.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ErrorClausulas):
        indexar_corpus()
    assert entorno.registro == []


def test_connection_is_closed_when_indexar_fails(entorno, monkeypatch):
    def falla(clausulas, prov, conn, permitir_borrados):
        raise RuntimeError("fallo de prueba")

    monkeypatch.setattr(indexador, "indexar", falla)
    with pytest.raises(RuntimeError):
        indexar_corpus()
    assert entorno.registro[-1] == ("cerrar",)
