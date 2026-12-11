"""Recuperador sobre pgvector: implementa el puerto EvidenceRetriever.

Busca en la tabla `clausulas` (ADR-004, D3) por distancia coseno (D2).
No conoce conceptos de seguros (ADR-003): el filtro llega ya construido.
"""

from collections.abc import Callable

import psycopg

from app.core.db import ErrorConfiguracion, _conectar
from app.core.embeddings import EmbeddingProvider
from app.core.pgvector import vector_to_text
from app.core.retrieval import (
    Evidence,
    EvidenceRetriever,
    MetadataFilter,
    RetrievalError,
)

# Modelos y dimensiones con los que se indexo cada fila.
_MODELOS = "SELECT DISTINCT modelo, dimensiones FROM clausulas"

# El nombre del campo y los valores del filtro van como parametros, nunca
# dentro del texto de la consulta. Los %s::vector reciben el mismo vector:
# el primero calcula la relevancia y el segundo ordena. Se ordena por
# distancia y, a igualdad, por source_id para que el resultado sea estable.
_BUSCAR = """
    SELECT source_id,
           1 - (embedding <=> %s::vector) AS relevance,
           hash_contenido,
           metadatos,
           titulo,
           texto
    FROM clausulas
    WHERE metadatos ->> %s::text = ANY(%s::text[])
    ORDER BY embedding <=> %s::vector, source_id
    LIMIT %s
"""


class PgvectorRetriever(EvidenceRetriever):
    """Recupera evidencias de la tabla `clausulas` con pgvector.

    `connect` abre una conexion nueva por llamada y se cierra al terminar.
    Por defecto es `_conectar`. Medido en el contenedor, abrir y cerrar la
    conexion cuesta unos 20 ms, frente a los 370-570 ms de una peticion
    completa, asi que no se usa un pool. Si hiciera falta, se pasaria
    `pool.connection` en `connect` sin tocar esta clase.
    """

    def __init__(
        self,
        provider: EmbeddingProvider,
        connect: Callable[[], psycopg.Connection] = _conectar,
    ) -> None:
        self._provider = provider
        self._connect = connect

    def retrieve(
        self, query: str, filter: MetadataFilter, k: int
    ) -> list[Evidence]:
        # 1. Entradas invalidas: se rechazan antes de llamar al proveedor
        # de embeddings, que cuesta dinero.
        if not isinstance(query, str) or not query.strip():
            raise RetrievalError("la consulta esta vacia o no es texto")
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise RetrievalError(f"k debe ser un entero >= 1, no {k!r}")
        if not isinstance(filter, MetadataFilter):
            raise RetrievalError("filter debe ser un MetadataFilter")

        # 2. Embedding de la consulta, sin recortarla. Es la llamada de
        # pago: va despues de validar las entradas. ErrorEmbeddings pasa
        # tal cual.
        vector = vector_to_text(self._provider.embed([query])[0])

        # 3. Comprobar el modelo y buscar, en una conexion que se cierra.
        try:
            with self._connect() as conn:
                self._comprobar_modelo(conn)
                filas = conn.execute(_BUSCAR, (
                    vector,
                    filter.field,
                    list(filter.values),
                    vector,
                    k,
                )).fetchall()
        except ErrorConfiguracion as e:
            # Solo el nombre de la variable que falta, nunca su valor.
            raise RetrievalError(
                f"configuracion de la base incompleta: {e}"
            ) from e
        except psycopg.Error as e:
            # Solo el nombre del tipo: el mensaje de psycopg puede llevar
            # datos de la conexion. La causa completa queda encadenada.
            raise RetrievalError(
                f"fallo de la base al recuperar: {type(e).__name__}"
            ) from e

        # 5. Cada Evidence se valida al construirse (RetrievalError).
        return [
            Evidence(
                source_id=source_id,
                relevance=float(relevance),
                content_hash=hash_contenido,
                metadata=metadatos,
                title=titulo,
                text=texto,
            )
            for (
                source_id, relevance, hash_contenido, metadatos, titulo, texto
            ) in filas
        ]

    def _comprobar_modelo(self, conn: psycopg.Connection) -> None:
        """Falla si alguna fila se indexo con otro modelo o dimensiones.

        Comparar vectores de modelos distintos da numeros sin sentido que
        parecerian una recuperacion valida.
        """
        esperado = (self._provider.modelo, self._provider.dimensiones)
        indexados = {tuple(f) for f in conn.execute(_MODELOS).fetchall()}
        if indexados - {esperado}:
            raise RetrievalError(
                f"la base se indexo con {sorted(indexados)} y el proveedor "
                f"actual es {esperado}: hay que reindexar"
            )
