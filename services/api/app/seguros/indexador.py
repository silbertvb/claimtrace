"""Indexador de clausulas (ADR-004, D3 y D5).

Lleva las clausulas a la tabla clausulas con su embedding y anota cada
pasada en indexaciones. La pasada es idempotente: solo se embeben las
clausulas nuevas o cambiadas, y las que ya no estan en el corpus se borran.

Tambien se puede ejecutar como comando:
python -m app.seguros.indexador [--permitir-borrados]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.logs import configurar_logs
from app.core.pgvector import vector_to_text
from app.seguros.clausulas import Clausula, cargar_clausulas

if TYPE_CHECKING:
    # Solo para las anotaciones: este modulo no importa psycopg ni el SDK.
    from app.core.embeddings import EmbeddingProvider
    from psycopg import Connection

log = logging.getLogger(__name__)

_UPSERT = """
    INSERT INTO clausulas
        (source_id, titulo, texto, metadatos, hash_contenido, embedding,
         modelo, dimensiones, indexada_en)
    VALUES (%s, %s, %s, %s::jsonb, %s, %s::vector, %s, %s, now())
    ON CONFLICT (source_id) DO UPDATE SET
        titulo = EXCLUDED.titulo,
        texto = EXCLUDED.texto,
        metadatos = EXCLUDED.metadatos,
        hash_contenido = EXCLUDED.hash_contenido,
        embedding = EXCLUDED.embedding,
        modelo = EXCLUDED.modelo,
        dimensiones = EXCLUDED.dimensiones,
        indexada_en = EXCLUDED.indexada_en
"""

_REGISTRO = """
    INSERT INTO indexaciones
        (hash_corpus, recuento_corpus, modelo, dimensiones, embebidas,
         eliminadas, indexada_en)
    VALUES (%s, %s, %s, %s, %s, %s, now())
"""


class ErrorIndexacion(Exception):
    """La pasada no se puede hacer; se detiene sin escribir nada."""


def etiquetas(clausula: Clausula) -> dict[str, str]:
    """Etiquetas de filtrado de la clausula, tal como van en metadatos.

    Es la unica definicion: la usan el UPSERT y la comparacion con la base.
    Si se anade una etiqueta, se anade aqui y en ningun otro sitio.
    """
    return {"ramo": clausula.ramo, "documento": clausula.documento}


def hash_contenido(clausula: Clausula) -> str:
    """SHA-256 (64 caracteres hexadecimales) de texto_indexable en UTF-8."""
    datos = clausula.texto_indexable.encode("utf-8")
    return hashlib.sha256(datos).hexdigest()


def hash_corpus(hashes: dict[str, str]) -> str:
    """SHA-256 del corpus a partir de {source_id: huella de la clausula}.

    La huella de cada clausula la da huella_clausula (contenido y etiquetas).
    Una linea por clausula, "source_id<tab>huella", ordenadas por source_id y
    unidas con salto de linea (sin salto final). Incluir el identificador
    detecta tambien que una clausula cambie de id sin cambiar de contenido.
    """
    lineas = "\n".join(f"{i}\t{h}" for i, h in sorted(hashes.items()))
    return hashlib.sha256(lineas.encode("utf-8")).hexdigest()


def _json_canonico(valor: dict[str, str]) -> str:
    """JSON con claves ordenadas y sin espacios, igual en cualquier sistema."""
    return json.dumps(valor, sort_keys=True, separators=(",", ":"))


def huella_clausula(clausula: Clausula, hash_: str) -> str:
    """Valor de la clausula en la huella del corpus: contenido y etiquetas.

    Las etiquetas van en JSON canonico; un tabulador dentro de un valor sale
    escapado (\\t), asi que la linea no se puede confundir con otra.
    """
    return f"{hash_}\t{_json_canonico(etiquetas(clausula))}"


@dataclass(frozen=True)
class Plan:
    """Lo que hay que hacer en una pasada, sin haber tocado nada todavia.

    a_embeber: clausulas nuevas o con hash, modelo o dimensiones o etiquetas
        distintos, en el orden del corpus.
    huerfanas: source_id que estan en la base y ya no en el corpus,
        ordenados.
    """

    a_embeber: list[Clausula]
    huerfanas: list[str]


def planificar(
    clausulas: list[Clausula],
    hashes: dict[str, str],
    actuales: dict[str, tuple[str, str, int, dict[str, str]]],
    modelo: str,
    dimensiones: int,
) -> Plan:
    """Decide que embeber y que borrar comparando el corpus con la base.

    Parametros:
        clausulas: el corpus, en el orden del archivo.
        hashes: {clause_id: hash_contenido} de ese corpus.
        actuales: lo que hay en la base, {source_id: (hash_contenido,
            modelo, dimensiones, etiquetas)}.
        modelo, dimensiones: los del proveedor de embeddings.
    """
    # actuales.get da None si la clausula no esta en la base, y None nunca
    # es igual a la tupla esperada: se embebe. Si esta, se embebe solo si
    # cambia el hash, el modelo, las dimensiones o las etiquetas.
    a_embeber = []
    for c in clausulas:
        esperado = (hashes[c.clause_id], modelo, dimensiones, etiquetas(c))
        if actuales.get(c.clause_id) != esperado:
            a_embeber.append(c)
    ids = {c.clause_id for c in clausulas}
    return Plan(a_embeber, sorted(set(actuales) - ids))


def indexar(
    clausulas: list[Clausula],
    proveedor: EmbeddingProvider,
    conn: Connection,
    permitir_borrados: bool = False,
) -> None:
    """Pone la tabla clausulas al dia con el corpus y anota la pasada.

    Parametros:
        clausulas: el corpus ya validado.
        proveedor: puerto de embeddings; de el salen modelo y dimensiones.
        conn: conexion con autocommit=True. La transaccion de escritura se
            abre aqui, despues de pedir los embeddings.
        permitir_borrados: sin el, la pasada se detiene si habria que
            borrar clausulas.

    Lanza:
        ErrorIndexacion: si habria que borrar clausulas y no se permite.
        ErrorEmbeddings: si falla la peticion de embeddings; no se escribe
            nada.
    """
    hashes = {c.clause_id: hash_contenido(c) for c in clausulas}
    filas = conn.execute(
        "SELECT source_id, hash_contenido, modelo, dimensiones, metadatos "
        "FROM clausulas"
    ).fetchall()
    actuales = {f[0]: (f[1], f[2], f[3], f[4]) for f in filas}
    plan = planificar(
        clausulas, hashes, actuales, proveedor.modelo, proveedor.dimensiones
    )

    if plan.huerfanas and not permitir_borrados:
        primeras = ", ".join(plan.huerfanas[:5])
        raise ErrorIndexacion(
            f"se borrarian {len(plan.huerfanas)} clausulas que ya no estan "
            f"en el corpus ({primeras}); si es intencionado, ejecutar el "
            "indexador con --permitir-borrados"
        )

    corpus = hash_corpus({
        c.clause_id: huella_clausula(c, hashes[c.clause_id])
        for c in clausulas
    })
    previa = conn.execute(
        "SELECT hash_corpus FROM indexaciones ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if previa is not None and previa[0] != corpus:
        log.warning("El corpus ha cambiado desde la indexacion anterior")

    # Los embeddings se piden antes de abrir la transaccion: una peticion
    # lenta no mantiene abierta una transaccion. Sin cambios no hay peticion
    # (embed([]) lanza ErrorEmbeddings).
    textos = [c.texto_indexable for c in plan.a_embeber]
    vectores = proveedor.embed(textos) if textos else []

    with conn.transaction():
        # strict=True: si el proveedor devuelve menos vectores de los
        # pedidos falla aqui y la transaccion se deshace.
        for c, v in zip(plan.a_embeber, vectores, strict=True):
            conn.execute(_UPSERT, (
                c.clause_id,
                c.titulo,
                c.texto,
                json.dumps(etiquetas(c)),
                hashes[c.clause_id],
                vector_to_text(v),
                proveedor.modelo,
                proveedor.dimensiones,
            ))
        ids = list(hashes)
        eliminadas = conn.execute(
            "DELETE FROM clausulas WHERE source_id <> ALL(%s)", (ids,)
        ).rowcount
        conn.execute(_REGISTRO, (
            corpus,
            len(clausulas),
            proveedor.modelo,
            proveedor.dimensiones,
            len(plan.a_embeber),
            eliminadas,
        ))

    log.info(
        "Indexacion terminada: %d clausulas, %d embebidas, %d eliminadas",
        len(clausulas), len(plan.a_embeber), eliminadas,
    )


def indexar_corpus(permitir_borrados: bool = False) -> None:
    """Indexa en la base las clausulas del corpus de DATA_DIR.

    Lo llaman el arranque de la API (sin permitir_borrados) y el comando
    python -m app.seguros.indexador.

    Lanza:
        ErrorIndexacion: si falta DATA_DIR o habria que borrar clausulas
            sin permiso.
        ErrorClausulas: si clausulas.json no es valido.
        ErrorEmbeddings: si falla la peticion de embeddings.
    """
    # openai solo esta instalado en el contenedor y psycopg solo hace falta
    # para conectar: se importan aqui para que importar este modulo no los
    # exija.
    from app.core.db import _conectar
    from app.core.openai_embeddings import OpenAIEmbeddings

    directorio = os.environ.get("DATA_DIR")
    if not directorio:
        raise ErrorIndexacion("falta la variable de entorno DATA_DIR")
    clausulas = cargar_clausulas(Path(directorio))
    proveedor = OpenAIEmbeddings()
    with _conectar(autocommit=True) as conn:
        indexar(clausulas, proveedor, conn, permitir_borrados)


def main() -> None:
    """Comando: python -m app.seguros.indexador [opciones]."""
    parser = argparse.ArgumentParser(
        description="Indexa las clausulas de DATA_DIR en la base."
    )
    parser.add_argument(
        "--permitir-borrados",
        action="store_true",
        help="borra de la base las clausulas que ya no estan en el corpus",
    )
    parser.add_argument(
        "--depurar",
        action="store_true",
        help="muestra la traza completa de los errores",
    )
    args = parser.parse_args()
    configurar_logs()
    # Importados aqui por la misma razon que en indexar_corpus.
    import psycopg

    from app.core.db import ErrorConfiguracion
    from app.core.embeddings import ErrorEmbeddings
    from app.core.migrations import ErrorMigracion, aplicar_migraciones
    from app.seguros.clausulas import ErrorClausulas

    try:
        aplicar_migraciones()
        indexar_corpus(args.permitir_borrados)
    except (
        ErrorMigracion, ErrorClausulas, ErrorIndexacion, ErrorEmbeddings,
        ErrorConfiguracion,
    ) as error:
        if args.depurar:
            raise
        log.error("%s", error)
        raise SystemExit(1)
    except psycopg.Error as error:
        # Su texto puede llevar host o usuario: solo se registra el tipo.
        if args.depurar:
            raise
        log.error("error de base de datos: %s", type(error).__name__)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
