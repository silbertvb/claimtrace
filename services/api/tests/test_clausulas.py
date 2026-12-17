"""Pruebas de seguros/clausulas.py: validacion y carga de clausulas."""

import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from app.seguros.clausulas import (
    CAMPOS,
    NOMBRE_ARCHIVO,
    RAMOS,
    Clausula,
    ErrorClausulas,
    cargar_clausulas,
)

RAIZ = Path(__file__).resolve().parents[3]


def datos_clausula(n=1, **cambios):
    """Diccionario de una clausula valida; `cambios` sustituye campos."""
    datos = {
        "clause_id": f"VRG-POL-HOG-{n}.1",
        "documento": "VRG-POL-HOG-1",
        "ramo": "hogar",
        "titulo": f"Titulo {n}",
        "texto": f"Texto de la clausula {n}.",
    }
    datos.update(cambios)
    return datos


def escribir(carpeta, datos):
    """Escribe clausulas.json (UTF-8) en `carpeta` y devuelve la carpeta."""
    ruta = carpeta / NOMBRE_ARCHIVO
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return carpeta


def par_con_mismo_contenido(ramo_a, ramo_b):
    """Dos clausulas con ids distintos y el mismo titulo y texto."""
    a = datos_clausula(1, ramo=ramo_a)
    b = datos_clausula(2, ramo=ramo_b, titulo=a["titulo"], texto=a["texto"])
    return [a, b]


# --- Clausula ------------------------------------------------------------


def test_una_clausula_valida_conserva_sus_campos():
    clausula = Clausula(**datos_clausula())
    assert clausula.clause_id == "VRG-POL-HOG-1.1"
    assert clausula.documento == "VRG-POL-HOG-1"
    assert clausula.ramo == "hogar"
    assert clausula.titulo == "Titulo 1"
    assert clausula.texto == "Texto de la clausula 1."


@pytest.mark.parametrize("campo", CAMPOS)
@pytest.mark.parametrize("valor", ["", "  ", None, 5], ids=repr)
def test_un_campo_vacio_o_que_no_es_texto_se_rechaza(campo, valor):
    with pytest.raises(ErrorClausulas) as info:
        Clausula(**datos_clausula(**{campo: valor}))
    assert campo in str(info.value)


@pytest.mark.parametrize("clause_id", ["POL-1", "vrg-1", " VRG-1"], ids=repr)
def test_el_identificador_debe_empezar_por_vrg(clause_id):
    with pytest.raises(ErrorClausulas) as info:
        Clausula(**datos_clausula(clause_id=clause_id))
    assert "VRG-" in str(info.value)


@pytest.mark.parametrize("ramo", ["Hogar", "moto", "hogar "], ids=repr)
def test_un_ramo_que_no_esta_en_la_lista_se_rechaza(ramo):
    with pytest.raises(ErrorClausulas) as info:
        Clausula(**datos_clausula(ramo=ramo))
    assert "no valido" in str(info.value)


@pytest.mark.parametrize("ramo", RAMOS)
def test_se_aceptan_los_tres_ramos(ramo):
    assert Clausula(**datos_clausula(ramo=ramo)).ramo == ramo


def test_una_clausula_es_inmutable():
    clausula = Clausula(**datos_clausula())
    with pytest.raises(FrozenInstanceError):
        clausula.ramo = "auto"


def test_el_texto_indexable_es_titulo_salto_de_linea_y_texto():
    clausula = Clausula(**datos_clausula())
    assert clausula.texto_indexable == "Titulo 1\nTexto de la clausula 1."


def test_el_ramo_no_cambia_el_texto_indexable():
    # Misma clausula en dos ramos: mismo vector y mismo hash (ADR-004, D3).
    hogar = Clausula(**datos_clausula(1, ramo="hogar"))
    auto = Clausula(
        **datos_clausula(
            1, ramo="auto", clause_id="VRG-POL-AUT-1.1",
            documento="VRG-POL-AUT-1",
        )
    )
    assert hogar.texto_indexable == auto.texto_indexable


# --- cargar_clausulas: lectura del archivo -------------------------------


def test_se_cargan_las_clausulas_en_el_orden_del_archivo(tmp_path):
    escribir(
        tmp_path, [datos_clausula(3), datos_clausula(1), datos_clausula(2)]
    )
    resultado = cargar_clausulas(tmp_path)
    assert all(isinstance(c, Clausula) for c in resultado)
    assert [c.clause_id for c in resultado] == [
        "VRG-POL-HOG-3.1",
        "VRG-POL-HOG-1.1",
        "VRG-POL-HOG-2.1",
    ]


def test_un_archivo_inexistente_da_error(tmp_path):
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert NOMBRE_ARCHIVO in str(info.value)
    assert isinstance(info.value.__cause__, OSError)


def test_un_json_roto_da_error(tmp_path):
    (tmp_path / NOMBRE_ARCHIVO).write_text("{no es json", encoding="utf-8")
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert isinstance(info.value.__cause__, json.JSONDecodeError)


def test_un_archivo_que_no_es_utf8_da_error(tmp_path):
    contenido = '[{"titulo": "p\u00f3liza"}]'.encode("latin-1")
    (tmp_path / NOMBRE_ARCHIVO).write_bytes(contenido)
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert NOMBRE_ARCHIVO in str(info.value)
    assert isinstance(info.value.__cause__, UnicodeDecodeError)


def test_el_archivo_se_lee_como_utf8(tmp_path):
    titulo = "Da\u00f1os por agua"
    escribir(tmp_path, [datos_clausula(1, titulo=titulo)])
    assert cargar_clausulas(tmp_path)[0].titulo == titulo


def test_el_nivel_superior_debe_ser_una_lista(tmp_path):
    escribir(tmp_path, {"clausulas": []})
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert "lista" in str(info.value)


def test_una_lista_vacia_da_error(tmp_path):
    escribir(tmp_path, [])
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert "vacia" in str(info.value)


# --- cargar_clausulas: reglas por elemento -------------------------------


def test_un_elemento_que_no_es_un_objeto_se_rechaza(tmp_path):
    escribir(tmp_path, [datos_clausula(1), "texto suelto"])
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert "elemento 1" in str(info.value)
    assert "no es un objeto" in str(info.value)


@pytest.mark.parametrize(
    "elemento",
    [
        {k: v for k, v in datos_clausula().items() if k != "texto"},
        datos_clausula(extra="x"),
    ],
    ids=["falta un campo", "sobra un campo"],
)
def test_los_campos_deben_ser_exactamente_los_cinco(tmp_path, elemento):
    escribir(tmp_path, [elemento])
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert "elemento 0" in str(info.value)
    assert "exactamente" in str(info.value)


def test_un_elemento_invalido_se_informa_con_su_identificador(tmp_path):
    escribir(tmp_path, [datos_clausula(1), datos_clausula(2, ramo="moto")])
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    mensaje = str(info.value)
    assert "problemas: 1" in mensaje
    assert "VRG-POL-HOG-2.1" in mensaje


def test_se_acumulan_los_problemas_de_varios_elementos(tmp_path):
    escribir(
        tmp_path,
        [
            datos_clausula(1, ramo="moto"),
            datos_clausula(2),
            datos_clausula(3, titulo=""),
        ],
    )
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    mensaje = str(info.value)
    assert "problemas: 2" in mensaje
    assert mensaje.count("\n- ") == 2
    assert "VRG-POL-HOG-1.1" in mensaje
    assert "VRG-POL-HOG-3.1" in mensaje


# --- cargar_clausulas: reglas entre elementos ----------------------------


def test_un_identificador_repetido_se_rechaza(tmp_path):
    escribir(
        tmp_path,
        [datos_clausula(1), datos_clausula(2, clause_id="VRG-POL-HOG-1.1")],
    )
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    assert "VRG-POL-HOG-1.1" in str(info.value)
    assert "identificador repetido" in str(info.value)


def test_el_mismo_contenido_se_permite_entre_hogar_y_auto(tmp_path):
    escribir(tmp_path, par_con_mismo_contenido("hogar", "auto"))
    assert len(cargar_clausulas(tmp_path)) == 2


@pytest.mark.parametrize(
    "ramos",
    [("hogar", "hogar"), ("auto", "auto"), ("hogar", "comun"),
     ("comun", "auto")],
    ids=str,
)
def test_el_contenido_que_el_ramo_no_separa_se_rechaza(tmp_path, ramos):
    escribir(tmp_path, par_con_mismo_contenido(*ramos))
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    mensaje = str(info.value)
    assert "contenido repetido sin separar por ramo" in mensaje
    assert "VRG-POL-HOG-1.1, VRG-POL-HOG-2.1" in mensaje


def test_un_elemento_invalido_queda_fuera_de_las_reglas_entre_objetos(
    tmp_path,
):
    # El segundo repite el id del primero, pero su ramo es invalido: solo
    # se informa del ramo, no del identificador repetido.
    escribir(
        tmp_path,
        [
            datos_clausula(1),
            datos_clausula(2, clause_id="VRG-POL-HOG-1.1", ramo="moto"),
        ],
    )
    with pytest.raises(ErrorClausulas) as info:
        cargar_clausulas(tmp_path)
    mensaje = str(info.value)
    assert "problemas: 1" in mensaje
    assert "identificador repetido" not in mensaje


# --- Corpus real ---------------------------------------------------------


def test_el_corpus_real_es_valido():
    # Si alguien rompe data/clausulas.json, la API no arrancaria (el lifespan
    # indexa el corpus): aqui se descubre antes.
    assert len(cargar_clausulas(RAIZ / "data")) >= 1
