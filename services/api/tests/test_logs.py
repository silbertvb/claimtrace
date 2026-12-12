"""Pruebas de core/logs.py: configuracion de los logs."""
import logging
from contextlib import contextmanager

from app.core.logs import configurar_logs


@contextmanager
def clean_root_logger():
    """Deja el logger raiz sin manejadores y lo restaura al salir.

    Hace falta porque pytest pone los suyos, y con ellos
    configurar_logs() no cambiaria nada.
    """
    root = logging.getLogger()
    handlers, level = root.handlers, root.level
    root.handlers = []
    root.setLevel(logging.WARNING)
    try:
        yield root
    finally:
        root.handlers = handlers
        root.setLevel(level)


def test_it_adds_one_stream_handler_at_info_level():
    with clean_root_logger() as root:
        configurar_logs()

        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0], logging.StreamHandler)
        assert root.level == logging.INFO


def test_the_line_has_utc_time_level_and_logger_name():
    record = logging.makeLogRecord(
        {"name": "app.test", "levelname": "INFO", "msg": "hola",
         "created": 0}
    )
    with clean_root_logger() as root:
        configurar_logs()

        line = root.handlers[0].format(record)

    assert line == "1970-01-01T00:00:00Z INFO app.test: hola"


def test_an_existing_handler_is_left_alone():
    existing = logging.NullHandler()
    with clean_root_logger() as root:
        root.addHandler(existing)

        configurar_logs()

        assert root.handlers == [existing]
        assert root.level == logging.WARNING
