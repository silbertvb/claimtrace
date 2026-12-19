"""Pruebas de los argumentos y de la regla de una sola evaluacion.

Sin red. Los archivos se crean solo en carpetas temporales.
"""

import sys
from pathlib import Path

import pytest

import medir_recuperacion as medir

K_MAX = medir.K_MAXIMO
BARRIDO_MSG = "--barrido no se combina con --grupo, --k ni --prueba"
FIRST = "evaluacion-20260101T000000Z.json"
SECOND = "evaluacion-20260202T000000Z.json"


def parse_error(argv, capsys):
    """Ejecuta parsear_argumentos esperando un error y devuelve stderr."""
    with pytest.raises(SystemExit) as info:
        medir.parsear_argumentos(argv)
    assert info.value.code == 2
    return capsys.readouterr().err


def make_files(folder, names):
    for name in names:
        (folder / name).write_text("{}", encoding="utf-8")


class UnsortedFolder:
    """Carpeta falsa que devuelve sus archivos sin ordenar."""

    def __init__(self, names):
        self.names = names

    def glob(self, pattern):
        return [Path(name) for name in self.names]


# --- parsear_argumentos: argumentos no validos ---------------------------

ERROR_CASES = [
    pytest.param(
        ["--barrido", "r.json", "--grupo", "desarrollo"],
        BARRIDO_MSG,
        id="barrido-with-group",
    ),
    pytest.param(
        ["--barrido", "r.json", "--k", "5"],
        BARRIDO_MSG,
        id="barrido-with-k",
    ),
    pytest.param(
        ["--barrido", "r.json", "--k", "0"],
        BARRIDO_MSG,
        id="barrido-with-k-zero",
    ),
    pytest.param(
        ["--barrido", "r.json", "--prueba"],
        BARRIDO_MSG,
        id="barrido-with-test-flag",
    ),
    pytest.param(
        [],
        "--grupo es obligatorio salvo con --barrido",
        id="no-group",
    ),
    pytest.param(
        ["--grupo", "evaluacion"],
        "--k es obligatorio con --grupo evaluacion",
        id="evaluacion-without-k",
    ),
    pytest.param(
        ["--grupo", "regresion"],
        "--k es obligatorio con --grupo regresion",
        id="regresion-without-k",
    ),
    pytest.param(
        ["--grupo", "desarrollo", "--k", "0"],
        f"--k debe estar entre 1 y {K_MAX}",
        id="k-below-range",
    ),
    pytest.param(
        ["--grupo", "desarrollo", "--k", str(K_MAX + 1)],
        f"--k debe estar entre 1 y {K_MAX}",
        id="k-above-range",
    ),
    pytest.param(
        ["--grupo", "evaluacion", "--k", "5", "--prueba"],
        "--prueba no se admite con --grupo evaluacion",
        id="test-flag-with-evaluacion",
    ),
    pytest.param(
        ["--grupo", "otro", "--k", "3"],
        "invalid choice",
        id="unknown-group",
    ),
    pytest.param(
        ["--grupo", "desarrollo", "--k", "abc"],
        "invalid int value",
        id="k-not-a-number",
    ),
]


@pytest.mark.parametrize("argv, message", ERROR_CASES)
def test_invalid_arguments_end_with_code_2_and_a_message(
    argv, message, capsys
):
    assert message in parse_error(argv, capsys)


# --- parsear_argumentos: argumentos validos ------------------------------


def test_barrido_alone_needs_no_group_nor_k():
    args = medir.parsear_argumentos(["--barrido", "r.json"])
    assert args.barrido == "r.json"
    assert args.grupo is None
    assert args.k is None
    assert args.prueba is False


def test_desarrollo_without_k_uses_the_maximum():
    args = medir.parsear_argumentos(["--grupo", "desarrollo"])
    assert args.k == K_MAX


@pytest.mark.parametrize(
    "group, k",
    [
        ("desarrollo", 1),
        ("desarrollo", K_MAX),
        ("evaluacion", 5),
        ("regresion", 3),
    ],
)
def test_a_valid_k_is_kept(group, k):
    args = medir.parsear_argumentos(["--grupo", group, "--k", str(k)])
    assert (args.grupo, args.k, args.prueba) == (group, k, False)


@pytest.mark.parametrize("group", ["desarrollo", "regresion"])
def test_the_test_flag_is_accepted_outside_evaluacion(group):
    args = medir.parsear_argumentos(
        ["--grupo", group, "--k", "5", "--prueba"]
    )
    assert args.prueba is True


def test_without_a_list_it_reads_the_command_line(monkeypatch):
    argv = ["medir_recuperacion.py", "--grupo", "regresion", "--k", "3"]
    monkeypatch.setattr(sys, "argv", argv)
    args = medir.parsear_argumentos()
    assert (args.grupo, args.k) == ("regresion", 3)


def test_the_maximum_k_is_ten():
    # Fijado a proposito: cambiarlo debe ser una decision, no un descuido.
    assert medir.K_MAXIMO == 10


# --- comprobar_evaluacion_unica ------------------------------------------


@pytest.mark.parametrize("group", ["desarrollo", "regresion"])
def test_other_groups_ignore_previous_evaluations(group, tmp_path):
    make_files(tmp_path, [FIRST])
    assert medir.comprobar_evaluacion_unica(group, tmp_path) is None


def test_the_first_evaluation_is_allowed(tmp_path):
    assert medir.comprobar_evaluacion_unica("evaluacion", tmp_path) is None


def test_a_missing_folder_counts_as_no_previous_evaluation(tmp_path):
    folder = tmp_path / "no-existe"
    assert medir.comprobar_evaluacion_unica("evaluacion", folder) is None


def test_a_previous_evaluation_blocks_a_new_one(tmp_path):
    make_files(tmp_path, [FIRST])
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_evaluacion_unica("evaluacion", tmp_path)
    assert str(info.value) == (
        f"ya existe {FIRST}: la evaluacion se ejecuta una sola vez"
    )


def test_the_error_names_the_first_file_in_order():
    folder = UnsortedFolder([SECOND, FIRST])
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_evaluacion_unica("evaluacion", folder)
    assert FIRST in str(info.value)
    assert SECOND not in str(info.value)


@pytest.mark.parametrize(
    "name",
    [
        "desarrollo-20260101T000000Z.json",
        "regresion-20260101T000000Z.json",
        "evaluacion-20260101T000000Z.txt",
        "evaluacion-20260101T000000Z.json.bak",
        "evaluacion.json",
    ],
)
def test_other_files_are_not_previous_evaluations(name, tmp_path):
    make_files(tmp_path, [name])
    assert medir.comprobar_evaluacion_unica("evaluacion", tmp_path) is None
