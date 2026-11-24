"""Filtro de recuperacion por ramo (ADR-004, D2 y D3).

Una poliza es de un ramo especifico; las clausulas "comun" valen para
cualquiera. Este modulo traduce el ramo de la poliza al MetadataFilter
generico que entiende core/ (ADR-003).
"""

from app.core.retrieval import MetadataFilter
from app.seguros.clausulas import RAMOS

# "ramo" es la clave que el indexador guarda en `metadatos` y "comun" es
# un valor de RAMOS (clausulas.py). Estan repetidos aqui: si se renombran
# alli, el filtro dejaria de coincidir sin avisar (Pendientes Paso 17).
CAMPO_RAMO = "ramo"
RAMO_COMUN = "comun"
# Ramos que puede tener una poliza: todos menos "comun", que solo marca
# las clausulas validas para cualquier poliza.
RAMOS_POLIZA = tuple(r for r in RAMOS if r != RAMO_COMUN)


class RamoError(ValueError):
    """Ramo que no es de poliza (hogar o auto)."""


def filtro_por_ramo(ramo: str) -> MetadataFilter:
    """Filtro que deja pasar las clausulas del ramo y las comunes.

    Coincidencia exacta: "Hogar" o " hogar" se rechazan, no se normalizan
    (decision E4). Lanza RamoError si el ramo no es de poliza.
    """
    if ramo not in RAMOS_POLIZA:
        validos = ", ".join(RAMOS_POLIZA)
        raise RamoError(f"ramo {ramo!r} no valido: debe ser uno de {validos}")
    return MetadataFilter(CAMPO_RAMO, (ramo, RAMO_COMUN))
