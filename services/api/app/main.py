"""API de ClaimTrace: punto de entrada.

Registra /health (comprueba que el servicio arranca y llega a la base) y el
router de /retrieve (app/api/retrieve.py). La lógica de negocio restante
(triage, LangGraph) se añade en bloques posteriores.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.api.retrieve import router as retrieve_router
from app.api.validation import register_handlers
from app.core.db import ErrorConfiguracion, _conectar
from app.core.embeddings import ErrorEmbeddings
from app.core.logs import configurar_logs
from app.core.migrations import aplicar_migraciones
from app.seguros.indexador import indexar_corpus

configurar_logs()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Aplica las migraciones e indexa las cláusulas al arrancar.

    Si una migración o la indexación falla, la API no arranca.
    """
    aplicar_migraciones()
    try:
        indexar_corpus()
    except ErrorEmbeddings as error:
        # La causa encadenada lleva el texto del SDK, que con un 401 puede
        # incluir la clave enmascarada, y uvicorn imprime la traza entera.
        # El mensaje de ErrorEmbeddings es propio y basta para diagnosticar.
        raise RuntimeError(
            f"fallo la indexacion al arrancar: {error}"
        ) from None
    yield

app = FastAPI(title="ClaimTrace API", lifespan=lifespan)
register_handlers(app)
app.include_router(retrieve_router)


# PRIMER ENDPOINT DE CLAIMTRACE (Bloque 2/12).
# Sirve para comprobar que la API arranca y que llega a Postgres.
# Prueba: http://127.0.0.1:8000/docs -> GET /health -> Try it out -> Execute.
@app.get("/health")
def health() -> dict:
    """Comprueba que la API está viva y que llega a la base de datos.

    Devuelve:
        {"status": "ok", "db": "ok"} si todo responde.

    Lanza:
        HTTPException 503 si no se puede consultar la base.
    """
    try:
        with _conectar() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        # El texto de un error de psycopg puede llevar host o usuario: solo
        # se registra el de ErrorConfiguracion, que es propio.
        reason = type(exc).__name__
        if isinstance(exc, ErrorConfiguracion):
            reason = f"{reason}: {exc}"
        logger.error("db no disponible: %s", reason)
        raise HTTPException(
            status_code=503, detail=f"db no disponible: {type(exc).__name__}"
        )
    return {"status": "ok", "db": "ok"}
