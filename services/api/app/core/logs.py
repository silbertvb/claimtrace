"""Configuracion de logs compartida por la API y los comandos."""
import logging
import time

FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"
FORMATO_FECHA = "%Y-%m-%dT%H:%M:%SZ"


def configurar_logs() -> None:
    """Activa los logs en nivel INFO, con la hora en UTC.

    Se llama una vez desde cada punto de entrada (la API y los comandos).
    Si el logger raiz ya tiene un manejador, no cambia nada.
    """
    formateador = logging.Formatter(FORMATO, FORMATO_FECHA)
    formateador.converter = time.gmtime
    manejador = logging.StreamHandler()
    manejador.setFormatter(formateador)
    logging.basicConfig(level=logging.INFO, handlers=[manejador])
