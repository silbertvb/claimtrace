"""Tests de main(): el comando python -m app.seguros.indexador."""
import logging
import sys
from types import SimpleNamespace

import psycopg
import pytest

from app.core.db import ErrorConfiguracion
from app.core.embeddings import ErrorEmbeddings
from app.core.migrations import ErrorMigracion
from app.seguros import indexador
from app.seguros.clausulas import ErrorClausulas
from app.seguros.indexador import ErrorIndexacion


@pytest.fixture
def cli(monkeypatch):
    """Falsea los logs, las migraciones y la indexacion; anota el orden.

    Para que una de las dos fases falle, se asigna el error a
    `error_migraciones` o `error_indexar` antes de llamar a main.
    """
    estado = SimpleNamespace(
        registro=[], error_migraciones=None, error_indexar=None
    )

    def configurar_logs():
        estado.registro.append(("logs",))

    def aplicar_migraciones():
        estado.registro.append(("migraciones",))
        if estado.error_migraciones is not None:
            raise estado.error_migraciones

    def indexar_corpus(permitir_borrados=False):
        estado.registro.append(("indexar", permitir_borrados))
        if estado.error_indexar is not None:
            raise estado.error_indexar

    monkeypatch.setattr(indexador, "configurar_logs", configurar_logs)
    monkeypatch.setattr(
        "app.core.migrations.aplicar_migraciones", aplicar_migraciones
    )
    monkeypatch.setattr(indexador, "indexar_corpus", indexar_corpus)
    return estado


def _lanzar(monkeypatch, *argumentos):
    monkeypatch.setattr(sys, "argv", ["indexador", *argumentos])
    indexador.main()


def test_configures_logs_then_migrates_then_indexes(cli, monkeypatch):
    _lanzar(monkeypatch)
    assert cli.registro == [("logs",), ("migraciones",), ("indexar", False)]


def test_flag_allows_deleting(cli, monkeypatch):
    _lanzar(monkeypatch, "--permitir-borrados")
    assert cli.registro[-1] == ("indexar", True)


@pytest.mark.parametrize(
    "fase, error",
    [
        ("error_migraciones", ErrorMigracion("migracion rota")),
        ("error_indexar", ErrorClausulas("corpus roto")),
        ("error_indexar", ErrorIndexacion("indexacion rota")),
        ("error_indexar", ErrorEmbeddings("embeddings rotos")),
        ("error_migraciones", ErrorConfiguracion("falta una variable")),
    ],
    ids=[
        "migracion", "clausulas", "indexacion", "embeddings",
        "configuracion",
    ],
)
def test_expected_errors_exit_with_code_1_and_log_the_message(
    cli, monkeypatch, caplog, fase, error
):
    setattr(cli, fase, error)
    with caplog.at_level(logging.ERROR, logger="app.seguros.indexador"):
        with pytest.raises(SystemExit) as info:
            _lanzar(monkeypatch)
    assert info.value.code == 1
    registros = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert [r.getMessage() for r in registros] == [str(error)]
    assert registros[0].exc_info is None


def test_a_migration_error_stops_before_indexing(cli, monkeypatch):
    cli.error_migraciones = ErrorMigracion("migracion rota")
    with pytest.raises(SystemExit):
        _lanzar(monkeypatch)
    assert ("indexar", False) not in cli.registro


def test_debug_flag_lets_the_error_through_with_its_traceback(
    cli, monkeypatch, caplog
):
    cli.error_indexar = ErrorIndexacion("indexacion rota")
    with caplog.at_level(logging.ERROR, logger="app.seguros.indexador"):
        with pytest.raises(ErrorIndexacion):
            _lanzar(monkeypatch, "--depurar")
    assert caplog.records == []


def test_an_unexpected_error_is_not_hidden(cli, monkeypatch):
    cli.error_indexar = RuntimeError("fallo inesperado")
    with pytest.raises(RuntimeError):
        _lanzar(monkeypatch)


def test_an_unknown_argument_exits_with_code_2_and_does_nothing(
    cli, monkeypatch
):
    with pytest.raises(SystemExit) as info:
        _lanzar(monkeypatch, "--no-existe")
    assert info.value.code == 2
    assert cli.registro == []


def test_a_database_error_logs_only_the_type_name(
    cli, monkeypatch, caplog
):
    cli.error_migraciones = psycopg.OperationalError(
        "host=db password=secreta"
    )
    with caplog.at_level(logging.ERROR, logger="app.seguros.indexador"):
        with pytest.raises(SystemExit) as info:
            _lanzar(monkeypatch)
    assert info.value.code == 1
    registros = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert [r.getMessage() for r in registros] == [
        "error de base de datos: OperationalError"
    ]
    assert registros[0].exc_info is None
    assert "secreta" not in caplog.text
