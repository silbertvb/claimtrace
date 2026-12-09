"""Tests de core/pgvector.py: formato de texto de los vectores."""
import pytest

from app.core.pgvector import vector_to_text


def test_formats_vector_without_spaces():
    assert vector_to_text([0.5, 1.0, -2.25]) == "[0.5,1.0,-2.25]"


def test_formats_single_element():
    assert vector_to_text([3.0]) == "[3.0]"


def test_formats_empty_vector():
    assert vector_to_text([]) == "[]"


@pytest.mark.parametrize(
    "value",
    [0.1, 1 / 3, 1e-7, -2.5, 1e20, 123456789.123456789],
    ids=repr,
)
def test_text_reads_back_as_the_same_value(value):
    text = vector_to_text([value])
    assert float(text[1:-1]) == value
