"""Manejo de los errores de validacion (422) de la API.

El 422 por defecto de FastAPI repite en `input` el valor que envio el cliente,
sin tope de tamano y tambien para los campos que no se aceptan. Aqui cada
error se reduce a `type`, `loc` y `msg`.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    detail = [
        {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


def register_handlers(app: FastAPI) -> None:
    """Registra los manejadores de errores comunes en la aplicacion."""
    app.add_exception_handler(RequestValidationError, validation_error_handler)
