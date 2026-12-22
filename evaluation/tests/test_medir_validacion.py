"""Pruebas de la carga y la validacion de casos de medir_recuperacion.py.

Sin red. Los archivos se escriben solo en carpetas temporales.
"""

import json

import pytest

import medir_recuperacion as medir


def make_case(claim_id="CLM-1", **changes):
    """Caso valido sin abstencion; `changes` sustituye campos."""
    case = {
        "claim_id": claim_id,
        "policy_id": "POL-H",
        "texto": "se rompio una tuberia",
        "clausulas_esperadas": ["VRG-1"],
        "esperado_abstencion": False,
        "motivo_abstencion": None,
        "destino_esperado": "tramitacion",
    }
    case.update(changes)
    return case


POLICIES = [
    {"policy_id": "POL-H", "ramo": "hogar"},
    {"policy_id": "POL-A", "ramo": "auto"},
]
RAMOS = {"POL-H": "hogar", "POL-A": "auto"}


def make_split(groups, strata):
    """particion.json minimo: grupos por caso y recuento por estrato."""
    return {
        "casos": groups,
        "estratos": {name: {"n": n} for name, n in strata.items()},
    }


def records(*strata):
    return [{"estrato": name} for name in strata]


# --- cargar_json y cargar_datos ------------------------------------------


def test_load_json_reads_utf8(tmp_path):
    path = tmp_path / "datos.json"
    path.write_bytes('{"texto": "p\u00f3liza"}'.encode("utf-8"))
    assert medir.cargar_json(path) == {"texto": "p\u00f3liza"}


def test_load_json_converts_a_missing_file(tmp_path):
    path = tmp_path / "no-existe.json"
    with pytest.raises(medir.MedicionError) as info:
        medir.cargar_json(path)
    assert str(path) in str(info.value)
    assert isinstance(info.value.__cause__, FileNotFoundError)


def test_load_json_converts_a_generic_os_error(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("disco roto")

    monkeypatch.setattr("builtins.open", fail)
    with pytest.raises(medir.MedicionError) as info:
        medir.cargar_json(tmp_path / "datos.json")
    assert "disco roto" in str(info.value)


@pytest.mark.parametrize("content", ["", "{no es json", "[1,"], ids=repr)
def test_load_json_converts_invalid_json(tmp_path, content):
    path = tmp_path / "datos.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(medir.MedicionError) as info:
        medir.cargar_json(path)
    assert str(path) in str(info.value)
    assert isinstance(info.value.__cause__, json.JSONDecodeError)


def test_load_json_converts_a_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "datos.json"
    path.write_bytes('{"texto": "p\u00f3liza"}'.encode("latin-1"))
    with pytest.raises(medir.MedicionError) as info:
        medir.cargar_json(path)
    assert str(path) in str(info.value)
    assert isinstance(info.value.__cause__, UnicodeDecodeError)


def test_load_data_returns_cases_policies_and_split_in_order(
    tmp_path, monkeypatch
):
    for name in ("RECLAMACIONES", "POLIZAS", "PARTICION"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(name), encoding="utf-8")
        monkeypatch.setattr(medir, name, path)
    assert medir.cargar_datos() == ("RECLAMACIONES", "POLIZAS", "PARTICION")


# --- ramo_por_poliza y ramo_del_caso -------------------------------------


def test_ramo_by_policy_maps_each_policy_to_its_ramo():
    assert medir.ramo_por_poliza(POLICIES) == RAMOS


def test_ramo_by_policy_without_policies_is_empty():
    assert medir.ramo_por_poliza([]) == {}


def test_a_case_without_policy_has_no_ramo():
    assert medir.ramo_del_caso(make_case(policy_id=None), RAMOS) is None


@pytest.mark.parametrize("policy_id, ramo", sorted(RAMOS.items()))
def test_a_case_gets_the_ramo_of_its_policy(policy_id, ramo):
    case = make_case(policy_id=policy_id)
    assert medir.ramo_del_caso(case, RAMOS) == ramo


def test_a_case_with_an_unknown_policy_is_rejected():
    with pytest.raises(ValueError) as info:
        medir.ramo_del_caso(make_case(policy_id="POL-X"), RAMOS)
    assert str(info.value) == "CLM-1: la poliza POL-X no existe"


# --- estrato_del_caso ----------------------------------------------------


def test_without_abstention_the_stratum_is_the_destination():
    case = make_case(motivo_abstencion="fraude")
    assert medir.estrato_del_caso(case) == "tramitacion"


def test_with_abstention_the_stratum_is_the_reason():
    case = make_case(esperado_abstencion=True, motivo_abstencion="fraude")
    assert medir.estrato_del_caso(case) == "fraude"


def test_an_abstention_without_reason_is_rejected():
    case = make_case(esperado_abstencion=True)
    with pytest.raises(ValueError) as info:
        medir.estrato_del_caso(case)
    assert str(info.value) == "CLM-1: abstencion sin motivo"


# --- comprobar_estratos --------------------------------------------------


def test_matching_strata_give_no_problems():
    groups = {
        "desarrollo": records("a", "b"),
        "evaluacion": records("a"),
        "regresion": [],
    }
    split = make_split({}, {"a": 2, "b": 1})
    assert medir.comprobar_estratos(groups, split) == []


@pytest.mark.parametrize(
    "strata",
    [{"a": 3}, {"a": 1}, {"a": 2, "b": 1}, {"b": 2}, {}],
    ids=["less than declared", "more than declared", "missing stratum",
         "other name", "nothing declared"],
)
def test_different_strata_give_one_problem(strata):
    groups = {
        "desarrollo": records("a"),
        "evaluacion": records("a"),
        "regresion": [],
    }
    assert medir.comprobar_estratos(groups, make_split({}, strata)) == [
        "los estratos no coinciden con los de particion.json"
    ]


def test_regression_cases_do_not_count_in_the_strata():
    groups = {
        "desarrollo": records("a"),
        "evaluacion": [],
        "regresion": records("a", "b"),
    }
    split = make_split({}, {"a": 1})
    assert medir.comprobar_estratos(groups, split) == []


# --- validar_casos -------------------------------------------------------


def test_valid_cases_are_grouped_as_base_records():
    cases = [
        make_case("CLM-1"),
        make_case("CLM-2", policy_id="POL-A", texto="golpe"),
        make_case(
            "CLM-3", policy_id=None, clausulas_esperadas=[],
            esperado_abstencion=True, motivo_abstencion="sin-poliza",
            destino_esperado=None,
        ),
    ]
    split = make_split(
        {"CLM-1": "desarrollo", "CLM-2": "evaluacion", "CLM-3": "regresion"},
        {"tramitacion": 2},
    )
    assert medir.validar_casos(cases, POLICIES, split) == {
        "desarrollo": [{
            "claim_id": "CLM-1", "ramo": "hogar", "estrato": "tramitacion",
            "consulta": "se rompio una tuberia", "esperadas": ["VRG-1"],
        }],
        "evaluacion": [{
            "claim_id": "CLM-2", "ramo": "auto", "estrato": "tramitacion",
            "consulta": "golpe", "esperadas": ["VRG-1"],
        }],
        "regresion": [{
            "claim_id": "CLM-3", "ramo": None, "estrato": "sin-poliza",
            "consulta": "se rompio una tuberia", "esperadas": [],
        }],
    }


@pytest.mark.parametrize(
    "groups", [{}, {"CLM-1": "otro"}, {"CLM-1": None}], ids=repr
)
def test_a_case_without_a_valid_group_is_rejected(groups):
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, make_split(groups, {}))
    assert str(info.value) == (
        "CLM-1: no tiene grupo valido en particion.json"
    )


def test_an_invalid_group_skips_the_other_checks_of_that_case():
    case = make_case(policy_id="POL-X")
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, make_split({}, {}))
    assert "POL-X" not in str(info.value)


def test_all_the_problems_come_in_one_error():
    cases = [
        make_case("CLM-1"),
        make_case("CLM-2", policy_id="POL-X"),
        make_case("CLM-3", esperado_abstencion=True),
    ]
    split = make_split(
        {"CLM-2": "desarrollo", "CLM-3": "evaluacion"}, {}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    assert str(info.value) == (
        "CLM-1: no tiene grupo valido en particion.json; "
        "CLM-2: la poliza POL-X no existe; "
        "CLM-3: abstencion sin motivo"
    )


def test_strata_that_do_not_match_are_rejected():
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 2})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, split)
    assert str(info.value) == (
        "los estratos no coinciden con los de particion.json"
    )


def test_strata_are_not_checked_when_a_case_has_problems():
    cases = [make_case("CLM-1"), make_case("CLM-2", policy_id="POL-X")]
    split = make_split(
        {"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {"tramitacion": 99}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    assert str(info.value) == "CLM-2: la poliza POL-X no existe"


# --- validar_casos: campos que faltan y motivo vacio ---------------------


@pytest.mark.parametrize(
    "field, changes",
    [
        ("policy_id", {}),
        ("texto", {}),
        ("clausulas_esperadas", {}),
        ("esperado_abstencion", {}),
        ("destino_esperado", {}),
        ("motivo_abstencion", {"esperado_abstencion": True}),
    ],
    ids=["policy_id", "texto", "clausulas_esperadas", "esperado_abstencion",
         "destino_esperado", "motivo_abstencion"],
)
def test_a_case_with_a_missing_field_is_rejected(field, changes):
    case = make_case(**changes)
    del case[field]
    split = make_split({"CLM-1": "desarrollo"}, {})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    assert str(info.value) == f"CLM-1: faltan campos: {field}"


def test_a_case_without_claim_id_is_named_by_its_position():
    case = make_case("CLM-2")
    del case["claim_id"]
    split = make_split({"CLM-1": "desarrollo"}, {})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case(), case], POLICIES, split)
    assert str(info.value) == "caso 2: faltan campos: claim_id"


def test_missing_fields_come_with_the_other_problems():
    incomplete = make_case("CLM-1")
    del incomplete["texto"]
    del incomplete["clausulas_esperadas"]
    cases = [incomplete, make_case("CLM-2", policy_id="POL-X")]
    split = make_split({"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    assert str(info.value) == (
        "CLM-1: faltan campos: texto, clausulas_esperadas; "
        "CLM-2: la poliza POL-X no existe"
    )


@pytest.mark.parametrize("motive", ["", "   "], ids=["empty", "only spaces"])
def test_an_abstention_with_an_empty_motive_is_rejected(motive):
    case = make_case(esperado_abstencion=True, motivo_abstencion=motive)
    split = make_split({"CLM-1": "desarrollo"}, {motive: 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    assert str(info.value) == "CLM-1: abstencion sin motivo"


# --- validar_casos: polizas incompletas ----------------------------------


def validate_with_policies(policies):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    return str(info.value)


def test_a_policy_without_ramo_is_rejected():
    policies = [{"policy_id": "POL-H"}]
    assert validate_with_policies(policies) == "POL-H: faltan campos: ramo"


def test_a_policy_without_policy_id_is_named_by_its_position():
    policies = [POLICIES[0], {"ramo": "auto"}]
    assert validate_with_policies(policies) == (
        "poliza 2: faltan campos: policy_id"
    )


def test_all_the_policy_problems_come_in_one_error():
    policies = [{"policy_id": "POL-H"}, {}]
    assert validate_with_policies(policies) == (
        "POL-H: faltan campos: ramo; "
        "poliza 2: faltan campos: policy_id, ramo"
    )


@pytest.mark.parametrize(
    "ramo", [None, "", "   "], ids=["null", "empty", "only spaces"]
)
def test_a_policy_with_an_empty_ramo_is_rejected(ramo):
    policies = [{"policy_id": "POL-H", "ramo": ramo}]
    assert validate_with_policies(policies) == "POL-H: ramo vacio"


# --- validar_casos: particion.json incompleto ----------------------------


@pytest.mark.parametrize(
    "split, message",
    [
        ({"estratos": {}}, "falta casos o no es un objeto"),
        ({"casos": {"CLM-1": "desarrollo"}},
         "falta estratos o no es un objeto"),
        ({"casos": None, "estratos": {}}, "falta casos o no es un objeto"),
        ({"casos": {"CLM-1": "desarrollo"}, "estratos": []},
         "falta estratos o no es un objeto"),
        ({"casos": {"CLM-1": "desarrollo"},
          "estratos": {"tramitacion": {}}},
         "el estrato tramitacion no tiene n"),
        ({"casos": {"CLM-1": "desarrollo"}, "estratos": {"tramitacion": 1}},
         "el estrato tramitacion no tiene n"),
    ],
    ids=["no casos", "no estratos", "casos null", "estratos is a list",
         "stratum without n", "stratum is a number"],
)
def test_an_incomplete_split_is_rejected(split, message):
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, split)
    assert str(info.value) == f"particion.json: {message}"


def test_all_the_split_problems_come_in_one_error():
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, {})
    assert str(info.value) == (
        "particion.json: falta casos o no es un objeto; "
        "particion.json: falta estratos o no es un objeto"
    )


@pytest.mark.parametrize(
    "ramo", ["auto", "hogar"], ids=["other ramo", "same ramo"]
)
def test_a_repeated_policy_id_is_rejected(ramo):
    policies = [POLICIES[0], {"policy_id": "POL-H", "ramo": ramo}]
    assert validate_with_policies(policies) == "POL-H: policy_id repetido"


# --- forma de reclamaciones.json -----------------------------------------


@pytest.mark.parametrize("element", [None, 5, "x", []], ids=repr)
def test_a_case_that_is_not_an_object_is_rejected(element):
    cases = [make_case(), element]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    assert "caso 2: no es un objeto" in str(info.value)


def test_a_case_that_is_not_an_object_is_reported_with_the_others():
    cases = [None, {"claim_id": "CLM-9"}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "caso 1: no es un objeto" in message
    assert "CLM-9: faltan campos" in message


@pytest.mark.parametrize("root", [None, {}, {"a": 1}, "abc", 5], ids=repr)
def test_cases_that_are_not_a_list_are_rejected(root):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(root, POLICIES, split)
    assert "reclamaciones.json: no es una lista" in str(info.value)


def test_an_empty_list_of_cases_is_a_valid_shape():
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([], POLICIES, split)
    message = str(info.value)
    assert "los estratos no coinciden" in message
    assert "no es una lista" not in message


@pytest.mark.parametrize(
    "claim_id",
    [[], ["CLM-1"], {}, {"a": 1}, 5, None, "", "  "],
    ids=repr,
)
def test_a_case_whose_claim_id_is_not_a_text_is_rejected(claim_id):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(claim_id=claim_id)], POLICIES, split
        )
    assert "caso 1: claim_id debe ser un texto no vacio" in str(info.value)


@pytest.mark.parametrize(
    "policy_id",
    [[], ["POL-H"], {}, {"a": 1}, 5, "", "  "],
    ids=repr,
)
def test_a_case_whose_policy_id_is_not_a_text_or_null_is_rejected(policy_id):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(policy_id=policy_id)], POLICIES, split
        )
    assert (
        "CLM-1: policy_id debe ser un texto no vacio o null"
        in str(info.value)
    )


@pytest.mark.parametrize(
    "destination",
    [[], ["tramitacion"], {}, {"a": 1}, 5, None, "", "  "],
    ids=repr,
)
def test_a_case_whose_destino_esperado_is_not_a_text_is_rejected(
    destination,
):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(destino_esperado=destination)], POLICIES, split
        )
    assert (
        "CLM-1: destino_esperado debe ser un texto no vacio"
        in str(info.value)
    )


def test_ids_that_are_not_a_text_are_reported_with_the_others():
    cases = [
        make_case(claim_id=[]),
        make_case("CLM-2", policy_id=[]),
        make_case("CLM-3", destino_esperado=[]),
    ]
    split = make_split(
        {"CLM-2": "desarrollo", "CLM-3": "desarrollo"}, {"tramitacion": 2}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "caso 1: claim_id debe ser un texto no vacio" in message
    assert "CLM-2: policy_id debe ser un texto no vacio o null" in message
    assert "CLM-3: destino_esperado debe ser un texto no vacio" in message


@pytest.mark.parametrize(
    "clauses",
    [
        "VRG-1",
        [1],
        [["VRG-1"]],
        [""],
        ["  "],
        [None],
        ["VRG-1", 5],
        None,
        5,
        {},
        {"VRG-1": 1},
    ],
    ids=repr,
)
def test_a_case_whose_clausulas_esperadas_is_not_a_list_of_texts_is_rejected(
    clauses,
):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(clausulas_esperadas=clauses)], POLICIES, split
        )
    assert (
        "CLM-1: clausulas_esperadas debe ser una lista de textos no vacios"
        in str(info.value)
    )


@pytest.mark.parametrize(
    "clauses",
    [["VRG-1"], ["VRG-1", "VRG-2"], ["VRG-1", "VRG-1"]],
    ids=repr,
)
def test_a_case_whose_clausulas_esperadas_is_a_list_of_texts_is_accepted(
    clauses,
):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    result = medir.validar_casos(
        [make_case(clausulas_esperadas=clauses)], POLICIES, split
    )
    assert result["desarrollo"][0]["esperadas"] == clauses


def test_an_abstention_case_may_have_an_empty_list_of_clauses():
    case = make_case(
        esperado_abstencion=True,
        motivo_abstencion="sin-cobertura",
        clausulas_esperadas=[],
        destino_esperado=None,
    )
    split = make_split({"CLM-1": "desarrollo"}, {"sin-cobertura": 1})
    result = medir.validar_casos([case], POLICIES, split)
    assert result["desarrollo"][0]["esperadas"] == []


# Con abstencion no hay clausulas esperadas y sin ella tiene que haberlas:
# de eso depende que casos cuentan en el recall.
def test_a_case_without_abstention_needs_expected_clauses():
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(clausulas_esperadas=[])], POLICIES, split
        )
    assert str(info.value) == (
        "CLM-1: sin abstencion, clausulas_esperadas no puede estar vacia"
    )


def test_an_abstention_with_expected_clauses_is_rejected():
    case = make_case(
        esperado_abstencion=True, motivo_abstencion="sin-cobertura"
    )
    split = make_split({"CLM-1": "desarrollo"}, {"sin-cobertura": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    assert str(info.value) == (
        "CLM-1: con abstencion, clausulas_esperadas debe estar vacia"
    )


def test_every_incoherent_case_is_listed():
    cases = [
        make_case("CLM-1", clausulas_esperadas=[]),
        make_case(
            "CLM-2", esperado_abstencion=True,
            motivo_abstencion="sin-cobertura",
        ),
    ]
    split = make_split({"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    assert str(info.value) == (
        "CLM-1: sin abstencion, clausulas_esperadas no puede estar vacia; "
        "CLM-2: con abstencion, clausulas_esperadas debe estar vacia"
    )


# Con abstencion va motivo y no destino; sin ella, destino y no motivo.
# Asi cada caso dice una sola cosa: a que equipo va o por que no se decide.
def test_an_abstention_with_a_destination_is_rejected():
    case = make_case(
        esperado_abstencion=True, motivo_abstencion="sin-cobertura",
        clausulas_esperadas=[],
    )
    split = make_split({"CLM-1": "desarrollo"}, {"sin-cobertura": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    assert str(info.value) == (
        "CLM-1: con abstencion, destino_esperado debe ser null"
    )


def test_a_case_without_abstention_cannot_have_a_motive():
    case = make_case(motivo_abstencion="sin-cobertura")
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    assert str(info.value) == (
        "CLM-1: sin abstencion, motivo_abstencion debe ser null"
    )


@pytest.mark.parametrize("changes, unused, stratum", [
    (
        {
            "esperado_abstencion": True,
            "motivo_abstencion": "sin-cobertura",
            "clausulas_esperadas": [],
        },
        "destino_esperado",
        "sin-cobertura",
    ),
    ({}, "motivo_abstencion", "tramitacion"),
])
def test_the_unused_field_may_be_absent(changes, unused, stratum):
    case = make_case(**changes)
    del case[unused]
    split = make_split({"CLM-1": "desarrollo"}, {stratum: 1})
    result = medir.validar_casos([case], POLICIES, split)
    assert result["desarrollo"][0]["estrato"] == stratum


def test_clauses_that_are_not_texts_are_reported_with_the_others():
    cases = [
        make_case(clausulas_esperadas="VRG-1"),
        make_case("CLM-2", clausulas_esperadas=[1]),
    ]
    split = make_split(
        {"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {"tramitacion": 2}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "CLM-1: clausulas_esperadas debe ser una lista" in message
    assert "CLM-2: clausulas_esperadas debe ser una lista" in message


@pytest.mark.parametrize(
    "value",
    ["false", "true", "no", 0, 1, None, [], {}, ""],
    ids=repr,
)
def test_a_case_whose_esperado_abstencion_is_not_a_boolean_is_rejected(value):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(
            [make_case(esperado_abstencion=value)], POLICIES, split
        )
    assert (
        "CLM-1: esperado_abstencion debe ser true o false"
        in str(info.value)
    )


@pytest.mark.parametrize("value", ["false", 0, None], ids=repr)
def test_a_wrong_esperado_abstencion_is_not_blamed_on_a_missing_field(value):
    case = make_case(esperado_abstencion=value)
    del case["motivo_abstencion"]
    del case["destino_esperado"]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case], POLICIES, split)
    message = str(info.value)
    assert "CLM-1: esperado_abstencion debe ser true o false" in message
    assert "faltan campos" not in message


def test_values_that_are_not_booleans_are_reported_with_the_others():
    cases = [
        make_case(esperado_abstencion="false"),
        make_case("CLM-2", esperado_abstencion=0),
    ]
    split = make_split(
        {"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {"tramitacion": 2}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "CLM-1: esperado_abstencion debe ser true o false" in message
    assert "CLM-2: esperado_abstencion debe ser true o false" in message


@pytest.mark.parametrize(
    "texto",
    [5, None, "", "   ", [], ["se rompio una tuberia"], {}, {"a": 1}],
    ids=repr,
)
def test_a_case_whose_texto_is_not_a_text_is_rejected(texto):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case(texto=texto)], POLICIES, split)
    assert "CLM-1: texto debe ser un texto no vacio" in str(info.value)


def test_cases_without_a_usable_texto_are_reported_with_the_others():
    cases = [make_case(texto=""), make_case("CLM-2", texto=5)]
    split = make_split(
        {"CLM-1": "desarrollo", "CLM-2": "desarrollo"}, {"tramitacion": 2}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "CLM-1: texto debe ser un texto no vacio" in message
    assert "CLM-2: texto debe ser un texto no vacio" in message


# --- forma de polizas.json -----------------------------------------------


@pytest.mark.parametrize("element", [None, 5, "x", []], ids=repr)
def test_a_policy_that_is_not_an_object_is_rejected(element):
    policies = [POLICIES[0], element]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    assert "poliza 2: no es un objeto" in str(info.value)


def test_a_policy_that_is_not_an_object_is_reported_with_the_others():
    policies = [None, {"policy_id": "POL-X"}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    message = str(info.value)
    assert "poliza 1: no es un objeto" in message
    assert "POL-X: faltan campos: ramo" in message


@pytest.mark.parametrize("root", [None, {}, {"a": 1}, "abc", 5], ids=repr)
def test_policies_that_are_not_a_list_are_rejected(root):
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], root, split)
    assert "polizas.json: no es una lista" in str(info.value)


def test_an_empty_list_of_policies_is_a_valid_shape():
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], [], split)
    message = str(info.value)
    assert "CLM-1: la poliza POL-H no existe" in message
    assert "no es una lista" not in message


# --- forma de particion.json ---------------------------------------------


@pytest.mark.parametrize("root", [None, [], "x", 5], ids=repr)
def test_a_split_that_is_not_an_object_is_rejected(root):
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, root)
    assert "particion.json: no es un objeto" in str(info.value)


def test_a_split_that_is_not_an_object_is_reported_with_the_policies():
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], [None], [])
    message = str(info.value)
    assert "poliza 1: no es un objeto" in message
    assert "particion.json: no es un objeto" in message


def test_an_empty_split_object_is_reported_by_its_missing_fields():
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, {})
    message = str(info.value)
    assert "falta casos" in message
    assert "falta estratos" in message
    assert "particion.json: no es un objeto" not in message


@pytest.mark.parametrize(
    "policy_id",
    [[], ["POL-H"], {}, {"a": 1}, 5, None, "", "  "],
    ids=repr,
)
def test_a_policy_whose_policy_id_is_not_a_text_is_rejected(policy_id):
    policies = [POLICIES[0], {"policy_id": policy_id, "ramo": "auto"}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    assert "poliza 2: policy_id debe ser un texto no vacio" in str(
        info.value
    )


def test_a_policy_id_that_is_not_a_text_is_reported_with_the_others():
    policies = [{"policy_id": [], "ramo": "auto"}, {"policy_id": "POL-X"}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    message = str(info.value)
    assert "poliza 1: policy_id debe ser un texto no vacio" in message
    assert "POL-X: faltan campos: ramo" in message


# --- ramo de las polizas -------------------------------------------------


@pytest.mark.parametrize(
    "ramo", ["hogr", "Hogar", " hogar", "moto", "comun"], ids=repr
)
def test_a_policy_with_a_ramo_that_is_not_valid_is_rejected(ramo):
    policies = [POLICIES[0], {"policy_id": "POL-X", "ramo": ramo}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    message = str(info.value)
    assert "POL-X: ramo no valido" in message
    assert "debe ser exactamente uno de hogar, auto" in message


def test_every_policy_with_a_ramo_that_is_not_valid_is_reported():
    policies = [
        {"policy_id": "POL-X", "ramo": "hogr"},
        {"policy_id": "POL-Y", "ramo": "moto"},
    ]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    message = str(info.value)
    assert "POL-X: ramo no valido" in message
    assert "POL-Y: ramo no valido" in message


@pytest.mark.parametrize(
    "ramo, reason",
    [
        ("hogar ", "tiene espacios al principio o al final"),
        (" auto", "tiene espacios al principio o al final"),
        ("HOGAR", "las mayusculas no coinciden"),
        ("Auto", "las mayusculas no coinciden"),
        ("comun", "comun vale para clausulas, no para polizas"),
        ("Comun ", "comun vale para clausulas, no para polizas"),
    ],
    ids=[
        "trailing space", "leading space", "upper case", "capitalized",
        "comun", "comun capitalized",
    ],
)
def test_a_ramo_that_is_not_valid_names_its_cause_when_it_is_certain(
    ramo, reason
):
    policies = [POLICIES[0], {"policy_id": "POL-X", "ramo": ramo}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    assert str(info.value) == (
        f"POL-X: ramo no valido {ramo!r}, "
        f"debe ser exactamente uno de hogar, auto ({reason})"
    )


@pytest.mark.parametrize(
    "ramo", ["hgar", "bicicleta"], ids=["typo", "unknown"]
)
def test_a_ramo_without_a_certain_cause_names_none(ramo):
    policies = [POLICIES[0], {"policy_id": "POL-X", "ramo": ramo}]
    split = make_split({"CLM-1": "desarrollo"}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], policies, split)
    assert str(info.value) == (
        f"POL-X: ramo no valido {ramo!r}, "
        "debe ser exactamente uno de hogar, auto"
    )


def test_the_official_policies_use_only_valid_ramos():
    policies = medir.cargar_json(medir.POLIZAS)
    assert medir.problemas_en_polizas(policies) == []


# --- grupo de cada caso en particion.json --------------------------------


@pytest.mark.parametrize(
    "group", [[], ["desarrollo"], {}, {"a": 1}, 5, None], ids=repr
)
def test_a_group_that_is_not_a_text_is_rejected_without_crashing(group):
    split = make_split({"CLM-1": group}, {"tramitacion": 1})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([make_case()], POLICIES, split)
    assert "CLM-1: no tiene grupo valido en particion.json" in str(
        info.value
    )


def test_a_group_that_is_not_a_text_is_reported_with_the_others():
    cases = [make_case(), make_case("CLM-2", policy_id="POL-X")]
    split = make_split(
        {"CLM-1": [], "CLM-2": "desarrollo"}, {"tramitacion": 1}
    )
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos(cases, POLICIES, split)
    message = str(info.value)
    assert "CLM-1: no tiene grupo valido en particion.json" in message
    assert "CLM-2: la poliza POL-X no existe" in message


# Cada claim_id se mide una sola vez: un repetido falsearia el resultado.
def test_a_repeated_regression_case_is_an_error():
    case = make_case("CLM-R")
    split = make_split({"CLM-R": "regresion"}, {})
    with pytest.raises(medir.MedicionError) as info:
        medir.validar_casos([case, dict(case)], POLICIES, split)
    assert str(info.value) == "CLM-R: claim_id repetido"


# --- clausulas esperadas frente a clausulas.json -------------------------


CLAUSES = [
    {"clause_id": "VRG-H", "ramo": "hogar"},
    {"clause_id": "VRG-A", "ramo": "auto"},
    {"clause_id": "VRG-C", "ramo": "comun"},
]


def expected_records(expected, ramo="hogar", claim_id="CLM-1"):
    return [{"claim_id": claim_id, "ramo": ramo, "esperadas": expected}]


# Una clausula que no existe o es de otro ramo no se puede recuperar nunca:
# bajaria el recall y pareceria un fallo de la busqueda.
@pytest.mark.parametrize("expected, ramo", [
    (["VRG-H"], "hogar"),
    (["VRG-C"], "auto"),
    (["VRG-A"], None),
    ([], "hogar"),
])
def test_expected_clauses_that_can_be_retrieved_are_accepted(expected, ramo):
    groups = {"desarrollo": expected_records(expected, ramo)}
    assert medir.comprobar_clausulas_esperadas(groups, CLAUSES) is None


def test_every_clause_that_cannot_be_retrieved_is_listed():
    groups = {
        "desarrollo": expected_records(["VRG-9"]),
        "evaluacion": expected_records(["VRG-A"], claim_id="CLM-2"),
    }
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_clausulas_esperadas(groups, CLAUSES)
    assert str(info.value) == (
        "CLM-1: la clausula VRG-9 no existe; "
        "CLM-2: la clausula VRG-A es de ramo auto y la poliza es hogar"
    )


@pytest.mark.parametrize("clauses, message", [
    ({}, "clausulas.json: no es una lista"),
    ([5], "clausula 1: no es un objeto"),
    (
        [{"ramo": "hogar"}],
        "clausula 1: clause_id y ramo deben ser textos no vacios",
    ),
    (
        [{"clause_id": "VRG-H", "ramo": None}],
        "clausula 1: clause_id y ramo deben ser textos no vacios",
    ),
    (CLAUSES + CLAUSES[:1], "VRG-H: clause_id repetido"),
])
def test_a_clause_file_with_a_wrong_shape_is_rejected(clauses, message):
    with pytest.raises(medir.MedicionError) as info:
        medir.comprobar_clausulas_esperadas({}, clauses)
    assert str(info.value) == message


def test_the_official_cases_expect_clauses_that_can_be_retrieved():
    groups = medir.validar_casos(*medir.cargar_datos())
    clauses = medir.cargar_json(medir.CLAUSULAS)
    assert medir.comprobar_clausulas_esperadas(groups, clauses) is None
