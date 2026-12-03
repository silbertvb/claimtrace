"""Medida de la recuperacion de ClaimTrace.

Trata a /retrieve como caja negra: no importa nada de app/ (ADR-004) y solo
usa la libreria estandar.

Carga data/reclamaciones.json, data/polizas.json y
evaluation/particion.json, y valida todos los casos antes de hacer ninguna
peticion.

Funciones puras del recall (sin red ni archivos).
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RECLAMACIONES = RAIZ / "data" / "reclamaciones.json"
POLIZAS = RAIZ / "data" / "polizas.json"
PARTICION = RAIZ / "evaluation" / "particion.json"

# Los tres grupos validos de 'particion.json'. Cualquier otro valor es un error
GRUPOS = ("desarrollo", "evaluacion", "regresion")


class MedicionError(Exception):
    """Error de la herramienta de medida: datos o ejecucion no validos."""


def cargar_json(ruta):
    """Lee un archivo JSON en UTF-8."""
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as error:
        raise MedicionError(f"No se puede leer {ruta}: {error}") from error


def cargar_datos():
    """Devuelve (casos, polizas, particion) tal como estan en disco."""
    return (
        cargar_json(RECLAMACIONES),
        cargar_json(POLIZAS),
        cargar_json(PARTICION),
    )


def ramo_por_poliza(polizas):
    """Diccionario policy_id -> ramo."""
    return {p["policy_id"]: p["ramo"] for p in polizas}


def ramo_del_caso(caso, ramos):
    """Ramo de la poliza del caso, o None si el caso no tiene poliza."""
    policy_id = caso["policy_id"]
    if policy_id is None:
        return None
    if policy_id not in ramos:
        raise ValueError(
            f"{caso['claim_id']}: la poliza {policy_id} no existe"
        )
    return ramos[policy_id]


def estrato_del_caso(caso):
    """Estrato del caso: motivo de abstencion o destino esperado.

    Misma regla que estrato() en evaluation/particionar.py.
    """
    if caso["esperado_abstencion"]:
        if caso["motivo_abstencion"] is None:
            raise ValueError(f"{caso['claim_id']}: abstencion sin motivo")
        return caso["motivo_abstencion"]
    return caso["destino_esperado"]


def comprobar_estratos(por_grupo, particion):
    """Devuelve los problemas entre los estratos y particion.json.

    Cuenta los casos de desarrollo y evaluacion por estrato (los de
    regresion no entran en el reparto) y compara con "estratos".
    """
    cuentas = {}
    for grupo in ("desarrollo", "evaluacion"):
        for registro in por_grupo[grupo]:
            nombre = registro["estrato"]
            cuentas[nombre] = cuentas.get(nombre, 0) + 1
    esperado = {k: v["n"] for k, v in particion["estratos"].items()}
    if cuentas != esperado:
        return ["los estratos no coinciden con los de particion.json"]
    return []


def validar_casos(casos, polizas, particion):
    """Valida todos los casos antes de hacer ninguna peticion.

    Devuelve un diccionario grupo -> lista de registros base (claim_id,
    ramo, estrato, consulta y esperadas). Si hay problemas lanza una sola
    MedicionError que los lista todos.
    """
    ramos = ramo_por_poliza(polizas)
    por_grupo = {grupo: [] for grupo in GRUPOS}
    problemas = []
    for caso in casos:
        claim_id = caso["claim_id"]
        grupo = particion["casos"].get(claim_id)
        if grupo not in por_grupo:
            problemas.append(
                f"{claim_id}: no tiene grupo valido en particion.json"
            )
            continue
        try:
            ramo = ramo_del_caso(caso, ramos)
            estrato = estrato_del_caso(caso)
        except ValueError as error:
            problemas.append(str(error))
            continue
        registro = {
            "claim_id": claim_id,
            "ramo": ramo,
            "estrato": estrato,
            "consulta": caso["texto"],
            "esperadas": caso["clausulas_esperadas"],
        }
        por_grupo[grupo].append(registro)
    if not problemas:
        problemas = comprobar_estratos(por_grupo, particion)
    if problemas:
        raise MedicionError("; ".join(problemas))
    return por_grupo


def _comparar(esperadas, devueltas, k):
    """Valida la entrada y devuelve (esperadas, encontradas) como conjuntos.

    Las esperadas son las clausulas que debia devolver /retrieve; las
    devueltas son los source_id que devolvio, en orden de relevancia.
    Una clausula repetida en las esperadas cuenta una sola vez.
    """
    if not esperadas:
        raise ValueError("esperadas esta vacio: el recall no esta definido")
    if k < 1:
        raise ValueError(f"k debe ser 1 o mayor, no {k}")
    esperadas = set(esperadas)
    return esperadas, esperadas & set(devueltas[:k])


def recall_en_k(esperadas, devueltas, k):
    """Fraccion de las esperadas que estan entre las k primeras devueltas."""
    esperadas, encontradas = _comparar(esperadas, devueltas, k)
    return len(encontradas) / len(esperadas)


def todas_recuperadas(esperadas, devueltas, k):
    """True si todas las esperadas estan entre las k primeras devueltas."""
    esperadas, encontradas = _comparar(esperadas, devueltas, k)
    return encontradas == esperadas


def resumir(por_grupo):
    """Imprime, por grupo, cuantos casos hay y cuantos se consultaran."""
    for grupo, registros in por_grupo.items():
        con_ramo = [r for r in registros if r["ramo"] is not None]
        medibles = [r for r in con_ramo if r["esperadas"]]
        omitidos = [r["claim_id"] for r in registros if r["ramo"] is None]
        print(
            f"{grupo}: casos={len(registros)} con_ramo={len(con_ramo)} "
            f"omitidos={len(omitidos)} medibles={len(medibles)}"
        )
        if omitidos:
            print("  sin poliza, omitidos: " + ", ".join(omitidos))


def main():
    try:
        casos, polizas, particion = cargar_datos()
        por_grupo = validar_casos(casos, polizas, particion)
    except MedicionError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    resumir(por_grupo)


if __name__ == "__main__":
    main()
