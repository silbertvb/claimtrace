"""Tests de seguros/indexador.py: funciones puras (sin base ni red)."""
import hashlib
from dataclasses import FrozenInstanceError, replace

import pytest

from app.seguros.clausulas import Clausula
from app.seguros.indexador import (
    Plan,
    _json_canonico,
    etiquetas,
    hash_contenido,
    hash_corpus,
    huella_clausula,
    planificar,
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


def _fila(clausula, hash_, modelo="m", dimensiones=3):
    """Fila de la base tal como la deja indexar (hash, modelo, dim, etiq.)."""
    return (hash_, modelo, dimensiones, etiquetas(clausula))


# --- conformidad: cada etiqueta cuenta en la comparacion y la huella --

# Valor distinto y valido para cada clave de etiqueta. Si se anade una
# etiqueta a etiquetas() hay que anadir aqui su valor: el test falla si no.
VALORES_ALTERNATIVOS = {"ramo": "auto", "documento": "otro_documento"}


@pytest.mark.parametrize("clave", sorted(etiquetas(_clausula())), ids=repr)
def test_every_label_key_is_compared_and_hashed(clave):
    assert clave in VALORES_ALTERNATIVOS, (
        f"la etiqueta {clave!r} no tiene valor alternativo en esta prueba"
    )
    base = _clausula()
    cambiada = replace(base, **{clave: VALORES_ALTERNATIVOS[clave]})
    assert etiquetas(cambiada)[clave] != etiquetas(base)[clave]
    # Entra en la huella del corpus...
    assert huella_clausula(cambiada, "h") != huella_clausula(base, "h")
    # ...y en la decision de que embeber.
    hashes = {base.clause_id: "h"}
    actuales = {base.clause_id: _fila(base, "h")}
    plan = planificar([cambiada], hashes, actuales, "m", 3)
    assert plan.a_embeber == [cambiada]


# --- planificar -------------------------------------------------------


def _dos_clausulas():
    uno = _clausula()
    dos = _clausula(clause_id="VRG-CG-HOG-3.1", titulo="Dos", texto="Tres")
    hashes = {uno.clause_id: "h1", dos.clause_id: "h2"}
    return uno, dos, hashes


def test_plan_is_a_frozen_dataclass():
    plan = Plan([], [])
    with pytest.raises(FrozenInstanceError):
        plan.huerfanas = ["x"]


def test_plan_embeds_everything_when_the_table_is_empty():
    uno, dos, hashes = _dos_clausulas()
    plan = planificar([uno, dos], hashes, {}, "m", 3)
    assert plan.a_embeber == [uno, dos]
    assert plan.huerfanas == []


def test_plan_does_nothing_when_everything_matches():
    uno, dos, hashes = _dos_clausulas()
    actuales = {uno.clause_id: _fila(uno, "h1"),
                dos.clause_id: _fila(dos, "h2")}
    plan = planificar([uno, dos], hashes, actuales, "m", 3)
    assert plan == Plan([], [])


@pytest.mark.parametrize(
    "fila",
    [
        ("otro", "m", 3, {"ramo": "hogar", "documento": "cg_hogar"}),
        ("h1", "otro-modelo", 3,
         {"ramo": "hogar", "documento": "cg_hogar"}),
        ("h1", "m", 4, {"ramo": "hogar", "documento": "cg_hogar"}),
        ("h1", "m", 3, {"ramo": "auto", "documento": "cg_hogar"}),
        ("h1", "m", 3, {"ramo": "hogar", "documento": "otro"}),
        ("h1", "m", 3, {"ramo": "hogar"}),
        ("h1", "m", 3, {}),
    ],
    ids=["hash", "modelo", "dimensiones", "ramo", "documento",
         "falta-etiqueta", "sin-etiquetas"],
)
def test_plan_reembeds_when_any_compared_value_differs(fila):
    uno, _, hashes = _dos_clausulas()
    plan = planificar([uno], {uno.clause_id: "h1"},
                      {uno.clause_id: fila}, "m", 3)
    assert plan.a_embeber == [uno]


def test_plan_reembeds_when_the_stored_labels_have_an_extra_key():
    uno, _, _ = _dos_clausulas()
    fila = ("h1", "m", 3,
            {"ramo": "hogar", "documento": "cg_hogar", "sobra": "x"})
    plan = planificar([uno], {uno.clause_id: "h1"},
                      {uno.clause_id: fila}, "m", 3)
    assert plan.a_embeber == [uno]


def test_plan_ignores_the_key_order_of_stored_labels():
    uno, _, _ = _dos_clausulas()
    fila = ("h1", "m", 3, {"documento": "cg_hogar", "ramo": "hogar"})
    plan = planificar([uno], {uno.clause_id: "h1"},
                      {uno.clause_id: fila}, "m", 3)
    assert plan.a_embeber == []


def test_plan_lists_orphans_sorted():
    uno, _, hashes = _dos_clausulas()
    # Insertadas en orden inverso: ni el orden de insercion ni el de un
    # conjunto dan el resultado esperado por casualidad.
    actuales = {uno.clause_id: _fila(uno, "h1")}
    for letra in "FEDCBA":
        actuales[f"VRG-{letra}"] = ("x", "m", 3, {})
    plan = planificar([uno], {uno.clause_id: "h1"}, actuales, "m", 3)
    assert plan.huerfanas == [f"VRG-{letra}" for letra in "ABCDEF"]
    assert plan.a_embeber == []


def test_plan_keeps_the_corpus_order_when_embedding():
    uno, dos, hashes = _dos_clausulas()
    actuales = {uno.clause_id: _fila(uno, "h1")}
    plan = planificar([dos, uno], hashes, actuales, "m", 3)
    assert plan.a_embeber == [dos]
    plan = planificar([dos, uno], hashes, {}, "m", 3)
    assert plan.a_embeber == [dos, uno]


def test_plan_mixes_new_changed_unchanged_and_orphans():
    uno, dos, hashes = _dos_clausulas()
    tres = _clausula(clause_id="VRG-CG-HOG-9.9", titulo="Tres", texto="x")
    hashes[tres.clause_id] = "h3"
    actuales = {
        uno.clause_id: _fila(uno, "h1"),
        dos.clause_id: _fila(dos, "viejo"),
        "VRG-BORRADA": ("x", "m", 3, {}),
    }
    plan = planificar([uno, dos, tres], hashes, actuales, "m", 3)
    assert plan.a_embeber == [dos, tres]
    assert plan.huerfanas == ["VRG-BORRADA"]
