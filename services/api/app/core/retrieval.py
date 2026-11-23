"""Puerto de recuperacion: busca las evidencias de una consulta.

Este modulo no depende de ninguna base de datos (no importa `psycopg`). Quien
lo use (/retrieve, las pruebas con falsos) solo conoce este contrato.
`core/` no conoce conceptos de seguros (ADR-003): aqui solo hay textos,
metadatos y filtros genericos.
"""

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

CAMPOS_TEXTO = ("source_id", "content_hash", "title", "text")


class RetrievalError(Exception):
    """Fallo al recuperar evidencias.

    Se usa para las entradas invalidas (filtro vacio, k menor que 1, consulta
    en blanco) y para envolver los errores de la base, con la causa
    encadenada. ErrorEmbeddings no se envuelve: pasa tal cual.
    """


@dataclass(frozen=True)
class MetadataFilter:
    """Condicion "field esta en values" sobre los metadatos de una evidencia.

    Es generico: no sabe que valores son validos para cada campo. Eso lo
    comprueba quien lo construye (por ejemplo, seguros/ con el ramo).
    """

    field: str
    values: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.field, str) or not self.field.strip():
            raise RetrievalError(
                f"filtro: el campo {self.field!r} esta vacio o no es texto"
            )
        # Una lista vacia no daria error en la base: devolveria cero
        # evidencias y pareceria una abstencion (decision 1b-ii).
        if not isinstance(self.values, tuple) or not self.values:
            raise RetrievalError(
                f"filtro {self.field!r}: values debe ser una tupla no vacia"
            )
        for valor in self.values:
            if not isinstance(valor, str) or not valor.strip():
                raise RetrievalError(
                    f"filtro {self.field!r}: el valor {valor!r} "
                    "esta vacio o no es texto"
                )


@dataclass(frozen=True)
class Evidence:
    """Una clausula recuperada, con su relevancia (ADR-004, D5).

    relevance es 1 - distancia coseno (D2): cuanto mayor, mas cercana a la
    consulta. content_hash es el SHA-256 de la cadena que se indexo. title y
    text van tal cual: el nucleo no conoce el separador de esa cadena, asi
    que el hash se verifica desde seguros/ (decision 1a).
    """

    source_id: str
    relevance: float
    content_hash: str
    metadata: dict[str, str]
    title: str
    text: str

    def __post_init__(self) -> None:
        # Mismo criterio que Clausula: las anotaciones de tipo no se
        # comprueban al ejecutar.
        for campo in CAMPOS_TEXTO:
            valor = getattr(self, campo)
            if not isinstance(valor, str) or not valor.strip():
                raise RetrievalError(
                    f"{self.source_id!r}: el campo {campo} "
                    "esta vacio o no es texto"
                )
        # bool es un int en Python: se excluye aparte. NaN e infinito
        # romperian el orden por relevance.
        if (
            isinstance(self.relevance, bool)
            or not isinstance(self.relevance, (int, float))
            or not math.isfinite(self.relevance)
        ):
            raise RetrievalError(
                f"{self.source_id!r}: relevance {self.relevance!r} "
                "no es un numero finito"
            )
        # frozen impide reasignar metadata, pero no modificar el dict. Limite
        # conocido: revisar al disenar el evento de auditoria (ADR-005,
        # Bloque 7), donde la evidencia pasara a ser un registro.
        if not isinstance(self.metadata, dict):
            raise RetrievalError(
                f"{self.source_id!r}: metadata debe ser un diccionario"
            )


class EvidenceRetriever(ABC):
    """Contrato de un recuperador de evidencias.

    Cada subclase debe definir `retrieve`. Si falta, crear el objeto falla
    con TypeError.
    """

    @abstractmethod
    def retrieve(
        self, query: str, filter: MetadataFilter, k: int
    ) -> list[Evidence]:
        """Busca las `k` evidencias mas relevantes para `query`.

        Solo cuentan las que cumplen `filter`, que es obligatorio. Devuelve
        la lista ordenada por relevance, de mayor a menor. Si hay menos de
        `k`, devuelve las que haya: ninguna no es un error. `query` se usa
        tal como llega, sin recortar. Lanza RetrievalError si la consulta
        esta en blanco, si k es menor que 1 o si falla la base.
        """
