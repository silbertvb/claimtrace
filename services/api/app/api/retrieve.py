"""Endpoint POST /retrieve: devuelve las evidencias de una consulta.

Es la tercera capa (ADR-003): importa de core/ y de seguros/, y ninguna de
las dos conoce a esta. Traduce HTTP a una llamada a EvidenceRetriever.

Seguridad: /retrieve no tiene autenticacion ni limite de frecuencia, y cada
peticion cuesta una llamada de embeddings. Por eso el puerto solo se publica
en 127.0.0.1 (docker-compose.yml). Hay que resolverlo antes de exponerlo
fuera de localhost (Pendientes Paso 17).
"""

import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.embeddings import ErrorEmbeddings
from app.core.openai_embeddings import OpenAIEmbeddings
from app.core.pgvector_retriever import PgvectorRetriever
from app.core.retrieval import EvidenceRetriever, RetrievalError
from app.seguros.filtros import RAMOS_POLIZA, RamoError, filtro_por_ramo

log = logging.getLogger(__name__)

# Una consulta mayor que MAX_QUERY_LENGTH se rechaza con 422 y no se recorta.
# 2000 caracteres es unas 7 veces la consulta mas larga de los casos de
# prueba (265), que son ficticios y cortos.
MAX_QUERY_LENGTH = 2000
# Con k = 6 el recall medio de desarrollo llega a su maximo y no mejora
# hasta 10. MAX_K es el tope de seguridad (cada peticion cuesta una llamada
# de embeddings) y la herramienta de medida necesita pedir 10.
DEFAULT_K = 6
MAX_K = 10

router = APIRouter()


class RetrieveRequest(BaseModel):
    """Cuerpo de POST /retrieve."""

    # Con 'forbid', un campo desconocido (por ejemplo "K" en vez de "k") da
    # error en vez de ignorarse y usar el valor por defecto sin avisar.
    model_config = ConfigDict(extra="forbid")

    consulta: str = Field(max_length=MAX_QUERY_LENGTH)
    ramo: str = Field(description="Ramo de la poliza: hogar o auto.")
    k: int = Field(default=DEFAULT_K, ge=1, le=MAX_K, strict=True)

    @field_validator("consulta")
    @classmethod
    def _consulta_no_vacia(cls, valor: str) -> str:
        # Se valida sin recortar: la consulta se usa y se devuelve tal cual.
        if not valor.strip():
            raise ValueError("la consulta esta en blanco")
        return valor

    @field_validator("ramo")
    @classmethod
    def _ramo_valido(cls, valor: str) -> str:
        # El mensaje de RamoError repite el ramo recibido, sin tope de
        # longitud; el 422 lleva uno fijo y no devuelve el valor.
        try:
            filtro_por_ramo(valor)
        except RamoError:
            validos = ", ".join(RAMOS_POLIZA)
            raise ValueError(
                f"ramo no valido: debe ser uno de {validos}"
            ) from None
        return valor


class FilterApplied(BaseModel):
    campo: str
    valores: list[str]


class EvidenceItem(BaseModel):
    source_id: str
    relevancia: float
    supera_umbral: bool | None = None  # null: aun no hay umbral
    hash_contenido: str
    metadatos: dict[str, str]
    titulo: str
    texto: str


class RetrieveResponse(BaseModel):
    """Lo pedido, el filtro aplicado y las evidencias, en orden."""

    consulta: str
    filtro_aplicado: FilterApplied
    k: int
    evidencias: list[EvidenceItem]
    umbral_aplicado: float | None = None  # null: aun no hay umbral
    abstencion: bool | None = None  # null: aun no hay umbral


def _no_disponible(exc: Exception) -> HTTPException:
    """503 con solo el nombre del tipo; el registro lleva lo mismo.

    No se registra la traza: su causa encadenada conserva el mensaje del
    SDK, que en un 401 incluye la clave enmascarada.
    """
    causa = exc.__cause__
    log.error(
        "Recuperacion no disponible: %s (causa: %s)",
        type(exc).__name__,
        type(causa).__name__ if causa is not None else "ninguna",
    )
    return HTTPException(
        status_code=503,
        detail=f"recuperacion no disponible: {type(exc).__name__}",
    )


@lru_cache
def _crear_recuperador() -> EvidenceRetriever:
    return PgvectorRetriever(OpenAIEmbeddings())


def get_retriever() -> EvidenceRetriever:
    """Recuperador de /retrieve, creado la primera vez que se usa.

    Si falta LLM_API_KEY la API arranca igual y /health funciona: el fallo
    aparece solo aqui. Un fallo no se guarda: la siguiente peticion
    vuelve a intentarlo. En las pruebas se sustituye con
    app.dependency_overrides.
    """
    try:
        return _crear_recuperador()
    except ErrorEmbeddings as exc:
        raise _no_disponible(exc) from exc


@router.post(
    "/retrieve",
    response_model=RetrieveResponse,
    responses={503: {"description": "Base o proveedor no disponibles"}},
)
def retrieve(
    peticion: RetrieveRequest,
    retriever: EvidenceRetriever = Depends(get_retriever),
) -> RetrieveResponse:
    """Evidencias de las clausulas del ramo (y las comunes) para la consulta.

    Es `def` y no `async def`: el recuperador bloquea (base y proveedor
    sincronos) y FastAPI ejecuta las `def` en un hilo aparte.
    """
    filtro = filtro_por_ramo(peticion.ramo)
    try:
        evidencias = retriever.retrieve(peticion.consulta, filtro, peticion.k)
    except (RetrievalError, ErrorEmbeddings) as exc:
        raise _no_disponible(exc) from exc
    # Se registra la longitud de la consulta, no su texto: puede llevar
    # datos personales.
    log.info(
        "retrieve: ramo=%s k=%d consulta_len=%d evidencias=%d",
        peticion.ramo, peticion.k, len(peticion.consulta), len(evidencias),
    )
    return RetrieveResponse(
        consulta=peticion.consulta,
        filtro_aplicado=FilterApplied(
            campo=filtro.field, valores=list(filtro.values)
        ),
        k=peticion.k,
        evidencias=[
            EvidenceItem(
                source_id=e.source_id,
                relevancia=e.relevance,
                hash_contenido=e.content_hash,
                metadatos=e.metadata,
                titulo=e.title,
                texto=e.text,
            )
            for e in evidencias
        ],
    )
