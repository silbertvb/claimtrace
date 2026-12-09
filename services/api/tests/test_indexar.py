"""Tests de indexar() con una conexion y un proveedor falsos (sin red)."""
import json
from contextlib import contextmanager

from app.core.pgvector import vector_to_text
from app.seguros.clausulas import Clausula
from app.seguros.indexador import (
    etiquetas,
    hash_contenido,
    hash_corpus,
    huella_clausula,
    indexar,
)

MODELO = "modelo-falso"
DIMENSIONES = 3


class _Resultado:
    """Lo que devuelve execute: filas, una fila o el recuento de borradas."""

    def __init__(self, filas=(), fila=None, rowcount=0):
        self._filas = list(filas)
        self._fila = fila
        self.rowcount = rowcount

    def fetchall(self):
        return self._filas

    def fetchone(self):
        return self._fila


class FakeConexion:
    """Responde a las consultas de indexar y anota todo en `eventos`.

    Anota lo mismo que se veria en una base real, en orden: lecturas,
    inicio y fin de la transaccion y cada escritura con sus parametros.
    """

    def __init__(self, eventos, filas=(), previa=None, eliminadas=0):
        self.eventos = eventos
        self.filas = filas
        self.previa = previa
        self.eliminadas = eliminadas

    def execute(self, sql, params=None):
        texto = " ".join(sql.split())
        if texto.startswith("SELECT source_id"):
            self.eventos.append(("leer-clausulas",))
            return _Resultado(filas=self.filas)
        if texto.startswith("SELECT hash_corpus"):
            self.eventos.append(("leer-previa",))
            return _Resultado(fila=self.previa)
        if texto.startswith("INSERT INTO clausulas"):
            self.eventos.append(("upsert", params))
            return _Resultado()
        if texto.startswith("DELETE FROM clausulas"):
            self.eventos.append(("borrar", params))
            return _Resultado(rowcount=self.eliminadas)
        if texto.startswith("INSERT INTO indexaciones"):
            self.eventos.append(("registro", params))
            return _Resultado()
        raise AssertionError(f"consulta inesperada: {texto}")

    @contextmanager
    def transaction(self):
        self.eventos.append(("begin",))
        try:
            yield
        except BaseException:
            self.eventos.append(("rollback",))
            raise
        self.eventos.append(("commit",))


class FakeProveedor:
    """Proveedor de embeddings que anota cada peticion en `eventos`."""

    modelo = MODELO
    dimensiones = DIMENSIONES

    def __init__(self, eventos):
        self.eventos = eventos

    def embed(self, textos):
        self.eventos.append(("embed", list(textos)))
        return [[float(i), 0.5, 0.25] for i in range(len(textos))]


def _clausula(numero, **cambios):
    datos = {
        "clause_id": f"VRG-CG-HOG-{numero}.1",
        "documento": "cg_hogar",
        "ramo": "hogar",
        "titulo": f"Titulo {numero}",
        "texto": f"Texto {numero}",
    }
    datos.update(cambios)
    return Clausula(**datos)


def _fila(clausula, **cambios):
    """Fila de la base, tal como la deja una pasada anterior."""
    datos = {
        "hash": hash_contenido(clausula),
        "modelo": MODELO,
        "dimensiones": DIMENSIONES,
        "etiquetas": etiquetas(clausula),
    }
    datos.update(cambios)
    return (clausula.clause_id, datos["hash"], datos["modelo"],
            datos["dimensiones"], datos["etiquetas"])


def _huella_del_corpus(clausulas):
    return hash_corpus({
        c.clause_id: huella_clausula(c, hash_contenido(c)) for c in clausulas
    })


def _ejecutar(clausulas, filas=(), previa=None, eliminadas=0):
    eventos = []
    conn = FakeConexion(eventos, filas, previa, eliminadas)
    indexar(clausulas, FakeProveedor(eventos), conn)
    return eventos


def _nombres(eventos):
    return [e[0] for e in eventos]


def test_up_to_date_corpus_asks_for_no_embeddings_and_only_logs():
    uno, dos = _clausula(1), _clausula(2)
    eventos = _ejecutar([uno, dos], filas=[_fila(uno), _fila(dos)])
    assert _nombres(eventos) == [
        "leer-clausulas", "leer-previa", "begin", "borrar", "registro",
        "commit",
    ]
    registro = eventos[4][1]
    assert registro == (
        _huella_del_corpus([uno, dos]), 2, MODELO, DIMENSIONES, 0, 0,
    )


def test_new_clauses_are_embedded_in_one_request_before_the_transaction():
    uno, dos = _clausula(1), _clausula(2)
    eventos = _ejecutar([uno, dos])
    assert _nombres(eventos) == [
        "leer-clausulas", "leer-previa", "embed", "begin", "upsert",
        "upsert", "borrar", "registro", "commit",
    ]
    assert eventos[2][1] == [uno.texto_indexable, dos.texto_indexable]


def test_upsert_writes_all_the_columns_of_the_clause():
    uno = _clausula(1)
    eventos = _ejecutar([uno])
    parametros = eventos[4][1]
    assert parametros[:3] == (uno.clause_id, uno.titulo, uno.texto)
    assert json.loads(parametros[3]) == etiquetas(uno)
    assert parametros[4:] == (
        hash_contenido(uno), vector_to_text([0.0, 0.5, 0.25]), MODELO,
        DIMENSIONES,
    )


def test_label_only_change_rewrites_the_labels_with_one_embedding():
    # H17.1: el texto no cambia, solo el documento de una clausula.
    uno, dos = _clausula(1), _clausula(2)
    vieja = _fila(dos, etiquetas={"ramo": "hogar", "documento": "viejo"})
    eventos = _ejecutar([uno, dos], filas=[_fila(uno), vieja])
    assert _nombres(eventos).count("upsert") == 1
    assert eventos[2] == ("embed", [dos.texto_indexable])
    upsert = [e for e in eventos if e[0] == "upsert"][0][1]
    assert upsert[0] == dos.clause_id
    assert json.loads(upsert[3]) == {"ramo": "hogar",
                                     "documento": "cg_hogar"}


def test_delete_receives_every_corpus_id_in_order():
    uno, dos = _clausula(1), _clausula(2)
    eventos = _ejecutar([dos, uno], filas=[_fila(uno), _fila(dos)])
    borrar = [e for e in eventos if e[0] == "borrar"][0]
    assert borrar[1] == ([dos.clause_id, uno.clause_id],)


def test_registry_counts_the_embedded_clauses():
    uno, dos = _clausula(1), _clausula(2)
    eventos = _ejecutar([uno, dos], filas=[_fila(uno)], eliminadas=0)
    registro = [e for e in eventos if e[0] == "registro"][0][1]
    assert registro == (
        _huella_del_corpus([uno, dos]), 2, MODELO, DIMENSIONES, 1, 0,
    )
