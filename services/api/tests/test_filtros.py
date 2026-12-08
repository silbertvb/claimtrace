"""Pruebas de seguros/filtros.py: filtro de recuperacion por ramo."""

import pytest

from app.core.retrieval import MetadataFilter
from app.seguros.filtros import (
    CAMPO_RAMO,
    RAMO_COMUN,
    RAMOS_POLIZA,
    RamoError,
    filtro_por_ramo,
)


def test_los_ramos_de_poliza_son_hogar_y_auto():
    assert set(RAMOS_POLIZA) == {"hogar", "auto"}


def test_comun_no_es_un_ramo_de_poliza():
    assert RAMO_COMUN not in RAMOS_POLIZA


@pytest.mark.parametrize("ramo", ["hogar", "auto"])
def test_el_filtro_deja_pasar_el_ramo_y_las_comunes(ramo):
    assert filtro_por_ramo(ramo) == MetadataFilter(
        CAMPO_RAMO, (ramo, RAMO_COMUN)
    )


@pytest.mark.parametrize(
    "ramo",
    ["Hogar", " hogar", "hogar ", "AUTO", "comun", "", "moto", None],
)
def test_un_ramo_no_valido_se_rechaza_sin_normalizar(ramo):
    with pytest.raises(RamoError):
        filtro_por_ramo(ramo)


def test_el_error_nombra_el_ramo_y_los_validos():
    with pytest.raises(RamoError) as info:
        filtro_por_ramo("moto")
    mensaje = str(info.value)
    assert "'moto'" in mensaje
    assert "hogar" in mensaje
    assert "auto" in mensaje


def test_ramo_error_es_un_value_error():
    # Pydantic convierte un ValueError en un 422 (api/retrieve.py).
    assert issubclass(RamoError, ValueError)
