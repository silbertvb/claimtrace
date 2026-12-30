"""Pruebas de particionar.py: reparto desarrollo, evaluacion y regresion.

Las pruebas escriben solo en carpetas temporales: evaluation/particion.json
es el reparto oficial y no se toca. Las dos ultimas lo leen sin modificarlo.
"""

import json

import pytest

import particionar
from medir_recuperacion import MedicionError

OFFICIAL_DATA = particionar.ENTRADA
OFFICIAL_PARTITION = particionar.SALIDA

# Datos inventados: la poliza de hogar puede pedir CL-1 y CL-COMUN.
POLICIES = [{"policy_id": "POL-H", "ramo": "hogar"}]
CLAUSES = [
    {"clause_id": "CL-1", "ramo": "hogar"},
    {"clause_id": "CL-AUTO", "ramo": "auto"},
    {"clause_id": "CL-COMUN", "ramo": "comun"},
]


def make_case(claim_id, destino="triage", abstencion=False, motivo=None):
    return {
        "claim_id": claim_id,
        "policy_id": None,
        "texto": "una reclamacion",
        "clausulas_esperadas": [] if abstencion else ["CL-1"],
        "esperado_abstencion": abstencion,
        "motivo_abstencion": motivo,
        "destino_esperado": None if abstencion else destino,
    }


def regression_cases():
    return [make_case(i, destino="apartado") for i in particionar.REGRESION]


def sample_cases():
    """Seis casos de un estrato, uno de otro y los cuatro de regresion."""
    cases = [make_case(f"CLM-100{i}") for i in range(1, 7)]
    cases.append(make_case("CLM-2001", abstencion=True, motivo="sin-poliza"))
    return cases + regression_cases()


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Entrada y salida en una carpeta temporal."""
    entrada = tmp_path / "reclamaciones.json"
    salida = tmp_path / "particion.json"
    monkeypatch.setattr(particionar, "ENTRADA", entrada)
    monkeypatch.setattr(particionar, "SALIDA", salida)
    for name, attribute, content in (
        ("polizas.json", "POLIZAS", POLICIES),
        ("clausulas.json", "CLAUSULAS", CLAUSES),
    ):
        path = tmp_path / name
        path.write_text(json.dumps(content), encoding="utf-8")
        monkeypatch.setattr(particionar, attribute, path)
    return entrada, salida


def partition(files, cases):
    """Ejecuta main() con esos casos y devuelve el JSON escrito."""
    entrada, salida = files
    entrada.write_text(json.dumps(cases), encoding="utf-8")
    particionar.main()
    return json.loads(salida.read_text(encoding="utf-8"))


# --- Funciones sueltas ---------------------------------------------------


@pytest.mark.parametrize(
    "n, expected",
    [(0, 0), (1, 1), (2, 1), (3, 2), (4, 3), (5, 3), (6, 4), (9, 6), (10, 7)],
)
def test_two_thirds_rounded_with_integers(n, expected):
    assert particionar.n_desarrollo(n) == expected


def test_the_hash_is_the_sha256_in_hexadecimal():
    assert particionar.huella("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_the_hash_encodes_in_utf8():
    assert particionar.huella("CLM-\u00f1") == (
        "f6b4f59ac187e02c82fd6f044c855cc4e95d6c12f691c973673c3aae2fc37943"
    )


def test_the_hash_has_64_lowercase_hex_characters():
    value = particionar.huella("CLM-0001")
    assert len(value) == 64
    assert value == value.lower()
    int(value, 16)


def test_an_abstention_case_goes_to_its_reason():
    case = make_case("CLM-1", abstencion=True, motivo="motivo")
    assert particionar.estrato(case) == "motivo"


def test_an_abstention_without_a_reason_is_an_error():
    case = make_case("CLM-9", abstencion=True, motivo=None)
    with pytest.raises(ValueError, match="CLM-9"):
        particionar.estrato(case)


@pytest.mark.parametrize("motive", ["", "   "], ids=["empty", "only spaces"])
def test_an_abstention_with_an_empty_reason_is_an_error(motive):
    case = make_case("CLM-9", abstencion=True, motivo=motive)
    with pytest.raises(ValueError, match="CLM-9: abstencion sin motivo"):
        particionar.estrato(case)


def test_a_case_without_abstention_goes_to_its_destination():
    case = make_case("CLM-1", destino="triage")
    assert particionar.estrato(case) == "triage"


# El booleano decide el estrato: con la regla de verdad, "false" contaria
# como abstencion.
FLAG_ERROR = "CLM-9: esperado_abstencion debe ser true o false"


@pytest.mark.parametrize("flag", ["false", "true", 0, 1, None, []], ids=repr)
def test_a_flag_that_is_not_a_boolean_is_an_error(flag):
    case = make_case("CLM-9", abstencion=flag, motivo="motivo")
    with pytest.raises(ValueError) as error:
        particionar.estrato(case)
    assert str(error.value) == FLAG_ERROR


def test_a_bad_flag_is_blamed_before_the_missing_reason():
    case = make_case("CLM-9", abstencion="false", motivo=None)
    with pytest.raises(ValueError) as error:
        particionar.estrato(case)
    assert str(error.value) == FLAG_ERROR


# El destino es el nombre del estrato: vacio cambiaria el reparto sin
# avisar, y con otro tipo fallaria sin decir que caso es.
DESTINATION_ERROR = "CLM-9: destino_esperado debe ser un texto no vacio"


@pytest.mark.parametrize("destino", ["", "   ", None, 5, True, []], ids=repr)
def test_a_destination_that_is_not_a_text_is_an_error(destino):
    case = make_case("CLM-9", destino=destino)
    with pytest.raises(ValueError) as error:
        particionar.estrato(case)
    assert str(error.value) == DESTINATION_ERROR


# Un campo ausente debe dar un error que nombre el caso y el campo.
@pytest.mark.parametrize(
    "abstencion, campo",
    [
        (False, "esperado_abstencion"),
        (True, "motivo_abstencion"),
        (False, "destino_esperado"),
    ],
)
def test_a_missing_field_is_named(abstencion, campo):
    case = make_case("CLM-9", abstencion=abstencion, motivo="motivo")
    del case[campo]
    with pytest.raises(ValueError) as error:
        particionar.estrato(case)
    assert str(error.value) == f"CLM-9: faltan campos: {campo}"


# --- main() con datos y rutas temporales ---------------------------------


def test_the_regression_cases_are_the_agreed_ones():
    # AVISO de particionar.py: cambiarlos invalida lo documentado.
    assert particionar.REGRESION == (
        "CLM-0011", "CLM-0012", "CLM-0013", "CLM-0016",
    )


def test_each_stratum_is_split_on_its_own(files):
    data = partition(files, sample_cases())
    assert data["estratos"] == {
        "sin-poliza": {"n": 1, "desarrollo": 1, "evaluacion": 0},
        "triage": {"n": 6, "desarrollo": 4, "evaluacion": 2},
    }
    assert data["recuentos"] == {
        "desarrollo": 5, "evaluacion": 2, "regresion": 4,
    }


def test_the_first_by_hash_go_to_development(files):
    cases = sample_cases()
    data = partition(files, cases)
    triage = [f"CLM-100{i}" for i in range(1, 7)]
    expected = sorted(triage, key=particionar.huella)[:4]
    development = [
        i for i in triage if data["casos"][i] == "desarrollo"
    ]
    assert sorted(development) == sorted(expected)


def test_the_regression_cases_stay_apart(files):
    data = partition(files, sample_cases())
    for claim_id in particionar.REGRESION:
        assert data["casos"][claim_id] == "regresion"
    assert sum(d["n"] for d in data["estratos"].values()) == 7


def test_the_cases_are_sorted_by_claim_id(files):
    data = partition(files, sample_cases())
    assert list(data["casos"]) == sorted(data["casos"])


def test_the_input_order_does_not_change_the_result(files):
    cases = sample_cases()
    first = partition(files, cases)
    text = files[1].read_text(encoding="utf-8")
    second = partition(files, list(reversed(cases)))
    assert second == first
    assert files[1].read_text(encoding="utf-8") == text


def test_a_missing_regression_case_stops_everything(files):
    cases = [c for c in sample_cases() if c["claim_id"] != "CLM-0016"]
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError, match="CLM-0016"):
        particionar.main()
    assert not files[1].exists()


def test_an_abstention_without_a_reason_writes_nothing(files):
    cases = sample_cases() + [make_case("CLM-3001", abstencion=True)]
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError, match="CLM-3001"):
        particionar.main()
    assert not files[1].exists()


def test_a_flag_that_is_not_a_boolean_writes_nothing(files):
    bad = make_case("CLM-9", abstencion="false", motivo="sin-poliza")
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError, match="CLM-9: esperado_abstencion"):
        particionar.main()
    assert not files[1].exists()


def test_an_empty_destination_writes_nothing(files):
    bad = make_case("CLM-9", destino="")
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError, match="CLM-9: destino_esperado"):
        particionar.main()
    assert not files[1].exists()


def test_a_missing_destination_writes_nothing(files):
    bad = make_case("CLM-9")
    del bad["destino_esperado"]
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError, match="CLM-9: faltan campos"):
        particionar.main()
    assert not files[1].exists()


# El claim_id identifica cada caso en el reparto: sin uno valido no se
# sabe que caso se esta repartiendo.
@pytest.mark.parametrize("claim_id", ["", "   ", 5, None, []], ids=repr)
def test_a_claim_id_that_is_not_a_text_writes_nothing(files, claim_id):
    cases = sample_cases() + [make_case(claim_id)]
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == "caso 12: claim_id debe ser un texto no vacio"
    assert not files[1].exists()


def test_a_missing_claim_id_gives_the_position(files):
    bad = make_case("x")
    del bad["claim_id"]
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == "caso 12: faltan campos: claim_id"
    assert not files[1].exists()


# Un texto o una lista en el sitio de un caso no deben acabar culpando
# a un claim_id ausente.
@pytest.mark.parametrize(
    "element", [None, 5, "texto", ["a"], "claim_id"], ids=repr
)
def test_an_element_that_is_not_an_object_writes_nothing(files, element):
    cases = sample_cases() + [element]
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == "caso 12: no es un objeto"
    assert not files[1].exists()


# Cada claim_id cuenta una sola vez: un repetido alteraria el reparto.
@pytest.mark.parametrize("claim_id", ["CLM-1001", "CLM-0011"])
def test_a_repeated_claim_id_writes_nothing(files, claim_id):
    cases = sample_cases() + [make_case(claim_id)]
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == f"{claim_id}: claim_id repetido"
    assert not files[1].exists()


# Los casos de regresion no entran en el reparto, pero sus datos deben
# ser validos: la medicion tambien los usa.
@pytest.mark.parametrize(
    "changes, field",
    [
        ({"esperado_abstencion": "false"}, "esperado_abstencion"),
        ({"destino_esperado": ""}, "destino_esperado"),
        ({"esperado_abstencion": True}, "abstencion sin motivo"),
    ],
    ids=["flag", "destination", "reason"],
)
def test_a_bad_regression_case_writes_nothing(files, changes, field):
    cases = sample_cases()
    cases[-1].update(changes)
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(ValueError, match=f"CLM-0016: {field}"):
        particionar.main()
    assert not files[1].exists()


# Las clausulas y el texto se usan al medir: mal formados, el reparto
# saldria de unos datos que la medicion rechaza.
@pytest.mark.parametrize(
    "field, value, rule",
    [
        ("clausulas_esperadas", "CL-1", "una lista de textos no vacios"),
        ("clausulas_esperadas", [""], "una lista de textos no vacios"),
        ("texto", "   ", "un texto no vacio"),
    ],
    ids=["clauses-text", "clauses-empty", "text-blank"],
)
def test_a_field_with_a_bad_value_writes_nothing(files, field, value, rule):
    bad = make_case("CLM-9")
    bad[field] = value
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == f"CLM-9: {field} debe ser {rule}"
    assert not files[1].exists()


@pytest.mark.parametrize("field", ["clausulas_esperadas", "texto"])
def test_a_missing_input_field_is_named(files, field):
    bad = make_case("CLM-9")
    del bad[field]
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == f"CLM-9: faltan campos: {field}"
    assert not files[1].exists()


# Con abstencion no hay clausulas que encontrar y sin ella tiene que
# haberlas: si no, el caso dice dos cosas a la vez.
@pytest.mark.parametrize(
    "abstencion, clauses, rule",
    [
        (True, ["CL-1"], "con abstencion, clausulas_esperadas debe estar "
         "vacia"),
        (False, [], "sin abstencion, clausulas_esperadas no puede estar "
         "vacia"),
    ],
    ids=["abstention", "no-abstention"],
)
def test_clauses_that_contradict_the_flag_write_nothing(
    files, abstencion, clauses, rule
):
    motivo = "sin-poliza" if abstencion else None
    bad = make_case("CLM-9", abstencion=abstencion, motivo=motivo)
    bad["clausulas_esperadas"] = clauses
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == f"CLM-9: {rule}"
    assert not files[1].exists()


# Con abstencion va motivo y no destino; sin ella, destino y no motivo.
@pytest.mark.parametrize(
    "abstencion, field, value, rule",
    [
        (True, "destino_esperado", "triage",
         "con abstencion, destino_esperado debe ser null"),
        (False, "motivo_abstencion", "sin-poliza",
         "sin abstencion, motivo_abstencion debe ser null"),
    ],
    ids=["abstention", "no-abstention"],
)
def test_a_field_that_contradicts_the_flag_writes_nothing(
    files, abstencion, field, value, rule
):
    motivo = "sin-poliza" if abstencion else None
    bad = make_case("CLM-9", abstencion=abstencion, motivo=motivo)
    bad[field] = value
    files[0].write_text(json.dumps(sample_cases() + [bad]), encoding="utf-8")
    with pytest.raises(ValueError) as error:
        particionar.main()
    assert str(error.value) == f"CLM-9: {rule}"
    assert not files[1].exists()


def test_the_file_is_utf8_with_lf_and_one_final_newline(files):
    cases = regression_cases() + [
        make_case("CLM-3001", abstencion=True, motivo="p\u00f3liza-vencida")
    ]
    partition(files, cases)
    raw = files[1].read_bytes()
    assert "p\u00f3liza-vencida".encode("utf-8") in raw
    assert b"\\u" not in raw
    assert b"\r" not in raw
    assert raw.endswith(b"}\n")


def make_policy_case(*clauses, claim_id="CLM-9"):
    case = make_case(claim_id)
    case["policy_id"] = "POL-H"
    case["clausulas_esperadas"] = list(clauses)
    return case


def rejected(files, cases, kind=MedicionError):
    """Mensaje con el que main() rechaza esos casos sin escribir nada."""
    files[0].write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(kind) as error:
        particionar.main()
    assert not files[1].exists()
    return str(error.value)


# La medicion solo puede encontrar clausulas que existan y sean del ramo
# de la poliza o comunes.
def test_clauses_of_the_policy_branch_and_common_ones_are_valid(files):
    cases = sample_cases() + [make_policy_case("CL-1", "CL-COMUN")]
    assert "CLM-9" in partition(files, cases)["casos"]


@pytest.mark.parametrize(
    "clause, problem",
    [
        ("CL-404", "la clausula CL-404 no existe"),
        ("CL-AUTO", "la clausula CL-AUTO es de ramo auto y la poliza es "
         "hogar"),
    ],
    ids=["unknown", "other-branch"],
)
def test_a_clause_that_cannot_be_retrieved_writes_nothing(
    files, clause, problem
):
    cases = sample_cases() + [make_policy_case(clause)]
    assert rejected(files, cases) == f"CLM-9: {problem}"


def test_all_the_unreachable_clauses_are_listed(files):
    cases = sample_cases() + [make_policy_case("CL-404")]
    cases[-2]["clausulas_esperadas"] = ["CL-405"]
    assert rejected(files, cases) == (
        "CLM-0016: la clausula CL-405 no existe; "
        "CLM-9: la clausula CL-404 no existe"
    )


@pytest.mark.parametrize(
    "policy_id, problem",
    [
        ("POL-404", "la poliza POL-404 no existe"),
        ("   ", "policy_id debe ser un texto no vacio o null"),
    ],
    ids=["unknown", "blank"],
)
def test_a_bad_policy_in_a_case_writes_nothing(files, policy_id, problem):
    bad = make_case("CLM-9")
    bad["policy_id"] = policy_id
    message = rejected(files, sample_cases() + [bad], ValueError)
    assert message == f"CLM-9: {problem}"


def test_a_case_without_the_policy_field_writes_nothing(files):
    bad = make_case("CLM-9")
    del bad["policy_id"]
    message = rejected(files, sample_cases() + [bad], ValueError)
    assert message == "CLM-9: faltan campos: policy_id"


@pytest.mark.parametrize(
    "name, content, problem",
    [
        ("polizas.json", {}, "polizas.json: no es una lista"),
        ("polizas.json", [None], "poliza 1: no es un objeto"),
        ("clausulas.json", {}, "clausulas.json: no es una lista"),
    ],
    ids=["policies-object", "policy-null", "clauses-object"],
)
def test_a_data_file_with_a_bad_shape_writes_nothing(
    files, name, content, problem
):
    path = files[0].with_name(name)
    path.write_text(json.dumps(content), encoding="utf-8")
    assert rejected(files, sample_cases()) == problem


@pytest.mark.parametrize("name", ["polizas.json", "clausulas.json"])
def test_a_data_file_that_cannot_be_read_writes_nothing(files, name):
    files[0].with_name(name).unlink()
    assert name in rejected(files, sample_cases())


# --- Reparto oficial, solo lectura ---------------------------------------


def test_the_official_partition_is_consistent_with_the_rules():
    official = json.loads(OFFICIAL_PARTITION.read_text(encoding="utf-8"))
    groups = list(official["casos"].values())
    for name in ("desarrollo", "evaluacion", "regresion"):
        assert official["recuentos"][name] == groups.count(name)
    apart = [i for i, g in official["casos"].items() if g == "regresion"]
    assert apart == sorted(particionar.REGRESION)
    for detail in official["estratos"].values():
        development = particionar.n_desarrollo(detail["n"])
        assert detail["desarrollo"] == development
        assert detail["evaluacion"] == detail["n"] - development


def test_the_official_data_give_the_official_partition(tmp_path, monkeypatch):
    salida = tmp_path / "particion.json"
    monkeypatch.setattr(particionar, "ENTRADA", OFFICIAL_DATA)
    monkeypatch.setattr(particionar, "SALIDA", salida)
    particionar.main()
    assert salida.read_text(encoding="utf-8") == (
        OFFICIAL_PARTITION.read_text(encoding="utf-8")
    )
