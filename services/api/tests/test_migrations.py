"""Pruebas de core/migrations.py con una conexion falsa y archivos temporales.

No usan red ni base real: `CARPETA` apunta a un directorio temporal y
`_conectar` devuelve una conexion falsa que anota lo que se le pide.
"""

import logging
from contextlib import contextmanager

import pytest

from app.core import migrations
from app.core.migrations import ErrorMigracion, aplicar_migraciones

# SHA-256 de b"SELECT 1;\n", calculado aparte con hashlib.
HASH_SELECT_1 = (
    "b4e0497804e46e0a0b0b8c31975b062152d551bac49c3c2e80932567b4085dcd"
)


class _Resultado:
    def __init__(self, filas):
        self._filas = filas

    def fetchone(self):
        return self._filas[0] if self._filas else None

    def fetchall(self):
        return self._filas


class FakeConexion:
    """Conexion falsa: guarda el registro de migraciones y los eventos."""

    def __init__(self):
        self.registro = {}  # version -> checksum
        self.falla_con = None  # SQL que lanza RuntimeError al ejecutarse
        self.eventos = []
        self.kwargs = None  # argumentos con los que se pidio la conexion
        self.cerrada = False

    def execute(self, sql, params=None):
        if sql == self.falla_con:
            raise RuntimeError("fallo de prueba")
        if sql.startswith("SELECT pg_advisory_lock"):
            self.eventos.append(("lock", params[0]))
        elif sql.startswith("CREATE TABLE IF NOT EXISTS migrations"):
            self.eventos.append(("crear-registro",))
        elif sql.startswith("SELECT checksum FROM migrations"):
            checksum = self.registro.get(params[0])
            return _Resultado([] if checksum is None else [(checksum,)])
        elif sql.startswith("SELECT version FROM migrations"):
            return _Resultado([(version,) for version in self.registro])
        elif sql.startswith("INSERT INTO migrations"):
            version, nombre, checksum = params
            self.registro[version] = checksum
            self.eventos.append(("registro", version, nombre))
        else:
            self.eventos.append(("sql", sql))
        return _Resultado([])

    @contextmanager
    def transaction(self):
        self.eventos.append(("begin",))
        try:
            yield
        except BaseException:
            self.eventos.append(("rollback",))
            raise
        self.eventos.append(("commit",))

    def close(self):
        self.cerrada = True
        self.eventos.append(("close",))


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    """Carpeta temporal en el lugar de la carpeta real de migraciones."""
    monkeypatch.setattr(migrations, "CARPETA", tmp_path)
    return tmp_path


@pytest.fixture
def conexion(monkeypatch):
    """Conexion falsa en el lugar de `_conectar`."""
    falsa = FakeConexion()

    def conectar(**kwargs):
        falsa.kwargs = kwargs
        return falsa

    monkeypatch.setattr(migrations, "_conectar", conectar)
    return falsa


def _escribir(carpeta, nombre, texto):
    """Escribe el archivo tal cual: `texto` conserva sus saltos de linea."""
    (carpeta / nombre).write_bytes(texto.encode("utf-8"))


# --- Nombres -------------------------------------------------------------


@pytest.mark.parametrize(
    "nombre",
    ["01-x.sql", "001_x.sql", "1-x.sql", "001-.sql", "abc-x.sql"],
    ids=repr,
)
def test_it_rejects_a_name_that_does_not_match_the_pattern(
    carpeta, conexion, nombre
):
    _escribir(carpeta, nombre, "SELECT 1;\n")
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    assert nombre in str(info.value)
    assert conexion.kwargs is None


def test_it_ignores_files_that_are_not_sql(carpeta, conexion):
    _escribir(carpeta, "LEEME.txt", "no es una migracion")
    assert aplicar_migraciones() == []


# --- Aplicacion ----------------------------------------------------------


def test_it_does_nothing_on_an_empty_folder(carpeta, conexion):
    assert aplicar_migraciones() == []
    assert conexion.eventos == [
        ("lock", 40001),
        ("crear-registro",),
        ("close",),
    ]


def test_it_applies_pending_migrations_in_order(carpeta, conexion):
    _escribir(carpeta, "002-b.sql", "SELECT 2;\n")
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    assert aplicar_migraciones() == ["001", "002"]
    assert conexion.eventos == [
        ("lock", 40001),
        ("crear-registro",),
        ("begin",),
        ("sql", "SELECT 1;\n"),
        ("registro", "001", "001-a.sql"),
        ("commit",),
        ("begin",),
        ("sql", "SELECT 2;\n"),
        ("registro", "002", "002-b.sql"),
        ("commit",),
        ("close",),
    ]


def test_it_connects_with_autocommit(carpeta, conexion):
    aplicar_migraciones()
    assert conexion.kwargs == {"autocommit": True}


def test_it_skips_applied_migrations(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    conexion.registro["001"] = HASH_SELECT_1
    assert aplicar_migraciones() == []
    assert conexion.eventos == [
        ("lock", 40001),
        ("crear-registro",),
        ("close",),
    ]


def test_it_applies_only_the_missing_ones(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    _escribir(carpeta, "002-b.sql", "SELECT 2;\n")
    conexion.registro["001"] = HASH_SELECT_1
    assert aplicar_migraciones() == ["002"]
    assert ("sql", "SELECT 1;\n") not in conexion.eventos
    assert ("sql", "SELECT 2;\n") in conexion.eventos


def test_it_logs_each_applied_migration(carpeta, conexion, caplog):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    with caplog.at_level(logging.INFO, logger="app.core.migrations"):
        aplicar_migraciones()
    assert "Migracion 001-a.sql aplicada" in caplog.text


# --- Checksum ------------------------------------------------------------


def test_it_fails_if_an_applied_migration_changed(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    conexion.registro["001"] = "checksum-antiguo"
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    mensaje = str(info.value)
    assert "001-a.sql" in mensaje
    assert "checksum-antiguo" in mensaje
    assert HASH_SELECT_1 in mensaje
    assert ("begin",) not in conexion.eventos
    assert conexion.cerrada


def test_it_normalizes_line_endings_before_hashing(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\r\n")
    aplicar_migraciones()
    assert conexion.registro["001"] == HASH_SELECT_1
    assert ("sql", "SELECT 1;\n") in conexion.eventos


# --- Fallos --------------------------------------------------------------


def test_it_rolls_back_a_failing_migration(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT boom;\n")
    _escribir(carpeta, "002-b.sql", "SELECT 2;\n")
    conexion.falla_con = "SELECT boom;\n"
    with pytest.raises(RuntimeError):
        aplicar_migraciones()
    assert conexion.registro == {}
    assert conexion.eventos[-3:] == [("begin",), ("rollback",), ("close",)]
    assert ("sql", "SELECT 2;\n") not in conexion.eventos
    assert conexion.cerrada


# --- Carpeta y registro --------------------------------------------------


def test_it_rejects_two_files_with_the_same_version(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    _escribir(carpeta, "001-b.sql", "SELECT 2;\n")
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    mensaje = str(info.value)
    assert "001-a.sql" in mensaje
    assert "001-b.sql" in mensaje
    assert conexion.kwargs is None


def test_it_lists_every_file_with_a_repeated_version(carpeta, conexion):
    for nombre in ["001-a.sql", "001-b.sql", "002-c.sql", "002-d.sql"]:
        _escribir(carpeta, nombre, "SELECT 1;\n")
    _escribir(carpeta, "003-e.sql", "SELECT 1;\n")
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    mensaje = str(info.value)
    assert "001-a.sql, 001-b.sql, 002-c.sql, 002-d.sql" in mensaje
    assert "003-e.sql" not in mensaje


def test_it_fails_if_a_registered_version_has_no_file(carpeta, conexion):
    _escribir(carpeta, "001-a.sql", "SELECT 1;\n")
    conexion.registro["001"] = HASH_SELECT_1
    conexion.registro["002"] = "checksum-de-otra-migracion"
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    assert "002" in str(info.value)
    assert conexion.eventos[:2] == [("lock", 40001), ("crear-registro",)]
    assert ("begin",) not in conexion.eventos
    assert conexion.cerrada


def test_it_applies_nothing_if_there_are_orphan_versions(carpeta, conexion):
    _escribir(carpeta, "002-b.sql", "SELECT 2;\n")
    conexion.registro["001"] = "checksum-de-otra-migracion"
    with pytest.raises(ErrorMigracion):
        aplicar_migraciones()
    assert ("sql", "SELECT 2;\n") not in conexion.eventos
    assert conexion.registro == {"001": "checksum-de-otra-migracion"}


def test_it_lists_the_orphan_versions_in_order(carpeta, conexion):
    for version in ["005", "003", "004", "001", "002"]:
        conexion.registro[version] = "checksum-" + version
    with pytest.raises(ErrorMigracion) as info:
        aplicar_migraciones()
    assert "001, 002, 003, 004, 005" in str(info.value)
