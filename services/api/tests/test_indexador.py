"""Tests de seguros/indexador.py: hashes, etiquetas y huellas (sin base)."""
import hashlib

import pytest

from app.seguros.clausulas import Clausula
from app.seguros.indexador import (
    _json_canonico,
    etiquetas,
    hash_contenido,
    hash_corpus,
    huella_clausula,
)

# SHA-256 calculados aparte, con hashlib, sobre el texto indicado.
HASH_TITULO_TEXTO = (
    "0a9a11eaf073597c0dcd03a697799d889245a914e1227cd75416c08ef1868bc3"
)
HASH_ACENTO_UTF8 = (
    "5adcd4312054d6212817ddde7fe68f9732a3a6deec16c6b95552a3dd67dfb74b"
)
HASH_CORPUS_A_B = (
    "fa4269b992beee5e81441ac9e72796d91c42378f8a062640167b948ff81f01ef"
)
HASH_VACIO = (
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
)


def _clausula(**cambios):
    datos = {
        "clause_id": "VRG-CG-HOG-1.1",
        "documento": "cg_hogar",
        "ramo": "hogar",
        "titulo": "Titulo",
        "texto": "Texto",
    }
    datos.update(cambios)
    return Clausula(**datos)


# --- hash_contenido ---------------------------------------------------


def test_content_hash_is_sha256_of_title_newline_text():
    assert hash_contenido(_clausula()) == HASH_TITULO_TEXTO


def test_content_hash_encodes_in_utf8():
    clausula = _clausula(titulo="T", texto="VER\u00c9GIDA")
    assert hash_contenido(clausula) == HASH_ACENTO_UTF8


def test_content_hash_ignores_labels_and_id():
    base = _clausula()
    otra = _clausula(clause_id="VRG-CG-AUT-1.1", documento="cg_auto",
                     ramo="auto")
    assert hash_contenido(base) == hash_contenido(otra)


@pytest.mark.parametrize("campo", ["titulo", "texto"])
def test_content_hash_changes_with_title_or_text(campo):
    cambiada = _clausula(**{campo: "Otro"})
    assert hash_contenido(cambiada) != hash_contenido(_clausula())


# --- hash_corpus ------------------------------------------------------


def test_corpus_hash_joins_sorted_lines_with_tabs_and_newlines():
    hashes = {"VRG-A": "h1", "VRG-B": "h2"}
    assert hash_corpus(hashes) == HASH_CORPUS_A_B


def test_corpus_hash_ignores_dict_order():
    directo = {"VRG-A": "h1", "VRG-B": "h2"}
    inverso = {"VRG-B": "h2", "VRG-A": "h1"}
    assert hash_corpus(directo) == hash_corpus(inverso)


def test_corpus_hash_includes_the_id():
    uno = {"VRG-A": "h1"}
    otro = {"VRG-B": "h1"}
    assert hash_corpus(uno) != hash_corpus(otro)


def test_corpus_hash_of_empty_corpus_is_hash_of_empty_text():
    assert hash_corpus({}) == HASH_VACIO


def test_corpus_hash_has_no_trailing_newline():
    # Con salto final seria el hash de "VRG-A\th1\n", otro distinto.
    sin_salto = hashlib.sha256(b"VRG-A\th1").hexdigest()
    assert hash_corpus({"VRG-A": "h1"}) == sin_salto


# --- etiquetas, _json_canonico y huella_clausula ---------------------


def test_labels_are_ramo_and_documento():
    assert etiquetas(_clausula()) == {
        "ramo": "hogar", "documento": "cg_hogar",
    }


def test_canonical_json_sorts_keys_and_has_no_spaces():
    assert _json_canonico({"ramo": "hogar", "documento": "d"}) == (
        '{"documento":"d","ramo":"hogar"}'
    )


def test_canonical_json_ignores_insertion_order():
    uno = {"a": "1", "b": "2"}
    otro = {"b": "2", "a": "1"}
    assert _json_canonico(uno) == _json_canonico(otro)


def test_canonical_json_escapes_non_ascii_and_tabs():
    texto = _json_canonico({"a": "\u00e9\tx"})
    assert texto == '{"a":"\\u00e9\\tx"}'
    assert "\t" not in texto


def test_clause_fingerprint_is_hash_tab_canonical_labels():
    huella = huella_clausula(_clausula(), "abc")
    assert huella == 'abc\t{"documento":"cg_hogar","ramo":"hogar"}'


def test_clause_fingerprint_changes_with_the_labels():
    base = _clausula()
    assert huella_clausula(base, "abc") != huella_clausula(
        _clausula(documento="otro"), "abc"
    )
