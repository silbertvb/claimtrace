"""Pruebas del arranque de una medicion de medir_recuperacion.py.

Sin red. Los archivos se escriben solo en carpetas temporales.
"""

import sys

import pytest

import medir_recuperacion as medir

POLICIES = [{"policy_id": "POL-H", "ramo": "hogar"}]
SPLIT = {
    "casos": {"CLM-1": "desarrollo"},
    "estratos": {"tramitacion": {"n": 1}},
}
EMPTY = ([], [], {"casos": {}, "estratos": {}})
GROUPS = ["desarrollo", "regresion", "evaluacion"]
CLAUSES = [{"clause_id": "VRG-1", "ramo": "hogar"}]


def record(claim_id="CLM-1", ramo="hogar"):
    return {
        "claim_id": claim_id,
        "ramo": ramo,
        "estrato": "tramitacion",
        "consulta": "se rompio una tuberia",
        "esperadas": [],
    }


def make_case():
    return {
        "claim_id": "CLM-1",
        "policy_id": "POL-H",
        "texto": "se rompio una tuberia",
        "clausulas_esperadas": ["VRG-1"],
        "esperado_abstencion": False,
        "motivo_abstencion": None,
        "destino_esperado": "tramitacion",
    }


def run_main(monkeypatch, folder, group, data):
    monkeypatch.setattr(medir, "RESULTADOS", folder)
    monkeypatch.setattr(medir, "cargar_datos", lambda: data)
    monkeypatch.setattr(medir, "cargar_json", lambda ruta: CLAUSES)
    argv = ["medir_recuperacion.py", "--grupo", group, "--k", "10"]
    monkeypatch.setattr(sys, "argv", argv)
    medir.main()


# --- un grupo sin casos que consultar ------------------------------------


@pytest.mark.parametrize("group", GROUPS)
def test_a_group_with_no_cases_is_rejected(group):
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_hay_casos(group, [])
    assert str(info.value) == (
        f"el grupo {group} no tiene casos con poliza que consultar"
    )


def test_a_group_where_no_case_has_a_policy_is_rejected():
    records = [record(ramo=None), record("CLM-2", ramo=None)]
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_hay_casos("evaluacion", records)
    assert "el grupo evaluacion no tiene casos con poliza" in str(info.value)


def test_a_group_with_one_case_with_a_policy_is_accepted():
    records = [record(ramo=None), record("CLM-2")]
    assert medir.comprobar_hay_casos("evaluacion", records) is None


@pytest.mark.parametrize("group", GROUPS)
def test_main_stops_without_writing_when_the_group_has_no_cases(
    group, monkeypatch, tmp_path, capsys
):
    with pytest.raises(SystemExit) as info:
        run_main(monkeypatch, tmp_path, group, EMPTY)
    assert info.value.code == 1
    assert list(tmp_path.iterdir()) == []
    message = f"Error: el grupo {group} no tiene casos con poliza"
    assert message in capsys.readouterr().err


def test_an_empty_evaluation_does_not_use_up_the_only_run(
    monkeypatch, tmp_path
):
    with pytest.raises(SystemExit):
        run_main(monkeypatch, tmp_path, "evaluacion", EMPTY)
    assert medir.comprobar_evaluacion_unica("evaluacion", tmp_path) is None


def test_main_still_writes_the_result_when_the_group_has_cases(
    monkeypatch, tmp_path
):
    def fake_query(registro, url=None):
        return {
            "claim_id": registro["claim_id"],
            "esperadas": [],
            "latencia_ms": 1.0,
            "incumplimientos_filtro": [],
            "evidencias": [],
        }

    monkeypatch.setattr(medir, "consultar_caso", fake_query)
    data = ([make_case()], POLICIES, SPLIT)
    run_main(monkeypatch, tmp_path, "desarrollo", data)
    names = [p.name for p in tmp_path.iterdir()]
    assert len(names) == 1 and names[0].startswith("desarrollo-")


def test_main_stops_before_querying_when_a_clause_does_not_exist(
    monkeypatch, tmp_path, capsys
):
    queries = []

    def fake_query(registro, url=None):
        queries.append(registro["claim_id"])
        return {
            "claim_id": registro["claim_id"],
            "esperadas": [],
            "latencia_ms": 1.0,
            "incumplimientos_filtro": [],
            "evidencias": [],
        }

    monkeypatch.setattr(medir, "consultar_caso", fake_query)
    case = make_case()
    case["clausulas_esperadas"] = ["VRG-9"]
    with pytest.raises(SystemExit) as info:
        run_main(monkeypatch, tmp_path, "desarrollo",
                 ([case], POLICIES, SPLIT))
    assert info.value.code == 1
    assert queries == []
    assert list(tmp_path.iterdir()) == []
    message = "Error: CLM-1: la clausula VRG-9 no existe"
    assert message in capsys.readouterr().err
