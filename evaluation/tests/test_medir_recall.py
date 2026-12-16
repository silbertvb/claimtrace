"""Pruebas del recall de medir_recuperacion.py.

Son funciones puras: sin red, sin archivos y sin escribir nada.
"""

import pytest

import medir_recuperacion as medir

RECALLS = [medir.recall_en_k, medir.todas_recuperadas]
RECALLS_PER_K = [medir.recall_por_k, medir.todas_recuperadas_por_k]


# --- recall_en_k ---------------------------------------------------------


@pytest.mark.parametrize(
    "k, expected", [(1, 0.5), (2, 0.5), (3, 1.0), (4, 1.0)]
)
def test_recall_counts_the_expected_found_in_the_first_k(k, expected):
    returned = ["a", "x", "b", "y"]
    assert medir.recall_en_k(["a", "b"], returned, k) == expected


def test_recall_is_a_fraction_of_the_expected():
    value = medir.recall_en_k(["a", "b", "c"], ["a"], 1)
    assert value == pytest.approx(1 / 3)


def test_the_order_of_the_returned_matters():
    assert medir.recall_en_k(["a"], ["x", "a"], 1) == 0.0
    assert medir.recall_en_k(["a"], ["x", "a"], 2) == 1.0


def test_nothing_returned_gives_zero():
    assert medir.recall_en_k(["a"], [], 3) == 0.0


def test_a_k_larger_than_the_returned_is_allowed():
    assert medir.recall_en_k(["a"], ["a"], 10) == 1.0


def test_extra_returned_do_not_change_the_recall():
    assert medir.recall_en_k(["a"], ["a", "x", "y"], 3) == 1.0


def test_a_repeated_expected_counts_once():
    assert medir.recall_en_k(["a", "a", "b"], ["a"], 1) == 0.5


def test_a_repeated_returned_still_takes_its_place():
    # La segunda "a" ocupa un puesto de los k: "b" queda fuera.
    assert medir.recall_en_k(["a", "b"], ["a", "a", "b"], 2) == 0.5


# --- todas_recuperadas ---------------------------------------------------


@pytest.mark.parametrize(
    "k, expected", [(1, False), (2, False), (3, True), (4, True)]
)
def test_all_recovered_needs_every_expected_within_k(k, expected):
    returned = ["a", "x", "b", "y"]
    assert medir.todas_recuperadas(["a", "b"], returned, k) is expected


def test_all_recovered_ignores_a_repeated_expected():
    assert medir.todas_recuperadas(["a", "a"], ["a"], 1) is True


def test_all_recovered_is_false_with_nothing_returned():
    assert medir.todas_recuperadas(["a"], [], 3) is False


# --- Validacion de la entrada (_comparar) -------------------------------


@pytest.mark.parametrize("function", RECALLS)
@pytest.mark.parametrize("expected", [[], (), None])
def test_an_empty_expected_is_an_error(function, expected):
    with pytest.raises(ValueError, match="esperadas esta vacio"):
        function(expected, ["a"], 1)


@pytest.mark.parametrize("function", RECALLS)
@pytest.mark.parametrize("k", [0, -1])
def test_a_k_below_one_is_an_error(function, k):
    with pytest.raises(ValueError, match="k debe ser 1 o mayor"):
        function(["a"], ["a"], k)


def test_an_empty_expected_is_reported_before_k():
    with pytest.raises(ValueError, match="esperadas esta vacio"):
        medir.recall_en_k([], ["a"], 0)


# --- Recall para cada k --------------------------------------------------


def test_recall_per_k_gives_one_value_per_k():
    result = medir.recall_por_k(["a", "b"], ["a", "x", "b"], 4)
    assert result == {1: 0.5, 2: 0.5, 3: 1.0, 4: 1.0}


def test_recall_per_k_never_decreases():
    returned = ["x", "c", "y", "a", "b"]
    result = medir.recall_por_k(["a", "b", "c"], returned, 5)
    values = list(result.values())
    assert list(result) == [1, 2, 3, 4, 5]
    assert values == sorted(values)
    assert values[0] == 0.0
    assert values[-1] == 1.0


def test_recall_per_k_matches_recall_in_k_for_each_k():
    expected = ["a", "b", "c"]
    returned = ["x", "c", "y", "a", "b"]
    result = medir.recall_por_k(expected, returned, 5)
    for k, value in result.items():
        assert value == medir.recall_en_k(expected, returned, k)


def test_recall_per_k_with_a_single_k():
    assert medir.recall_por_k(["a"], ["a"], 1) == {1: 1.0}


def test_all_recovered_per_k_gives_one_value_per_k():
    result = medir.todas_recuperadas_por_k(["a", "b"], ["a", "x", "b"], 4)
    assert result == {1: False, 2: False, 3: True, 4: True}


def test_all_recovered_per_k_with_a_single_k():
    assert medir.todas_recuperadas_por_k(["a"], ["a"], 1) == {1: True}


@pytest.mark.parametrize("function", RECALLS_PER_K)
@pytest.mark.parametrize("k_max", [0, -3])
def test_a_k_max_below_one_is_an_error(function, k_max):
    with pytest.raises(ValueError, match="k_max debe ser 1 o mayor"):
        function(["a"], ["a"], k_max)


@pytest.mark.parametrize("function", RECALLS_PER_K)
def test_per_k_with_an_empty_expected_is_an_error(function):
    with pytest.raises(ValueError, match="esperadas esta vacio"):
        function([], ["a"], 3)


@pytest.mark.parametrize("function", RECALLS_PER_K)
def test_k_max_is_checked_before_the_expected(function):
    with pytest.raises(ValueError, match="k_max debe ser 1 o mayor"):
        function([], ["a"], 0)
