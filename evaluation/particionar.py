"""Particion desarrollo/evaluacion de las reclamaciones de ClaimTrace.

Lee data/reclamaciones.json, data/polizas.json y data/clausulas.json y
escribe evaluation/particion.json.
Solo usa la libreria estandar. Es determinista: mismos datos y mismas
reglas dan siempre el mismo resultado.

Reglas (decision D2, documentadas en docs/evaluation.md):
- Los casos de regresion se apartan y no entran en el reparto.
- El resto se agrupa en estratos: el motivo de abstencion si el caso es
  de abstencion, y el destino esperado si no lo es.
- Dentro de cada estrato se ordenan los casos por SHA-256 de su claim_id.
- Los primeros (4n + 3) // 6 van a desarrollo (dos tercios redondeados
  con enteros) y el resto a evaluacion. Con n = 1 el caso va a desarrollo.
"""

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from medir_recuperacion import (
    MedicionError,
    cargar_json,
    comprobar_claim_id,
    comprobar_clausulas_esperadas,
    comprobar_coherencia_abstencion,
    comprobar_presente,
    comprobar_repetido,
    comprobar_tipos_del_caso,
    estrato_del_caso,
    problemas_en_polizas,
    ramo_del_caso,
    ramo_por_poliza,
)

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "data" / "reclamaciones.json"
SALIDA = RAIZ / "evaluation" / "particion.json"
POLIZAS = RAIZ / "data" / "polizas.json"
CLAUSULAS = RAIZ / "data" / "clausulas.json"

# Pruebas de regresion del filtro por ramo: se apartan del reparto.
REGRESION = ("CLM-0011", "CLM-0012", "CLM-0013", "CLM-0016")


def estrato(caso):
    """Devuelve el estrato de un caso: motivo de abstencion o destino.

    Falla si el caso no vale o se contradice.
    """
    comprobar_tipos_del_caso(caso)
    nombre = estrato_del_caso(caso)
    comprobar_coherencia_abstencion(caso)
    return nombre


def huella(claim_id):
    """SHA-256 del claim_id en hexadecimal: orden estable entre equipos."""
    return hashlib.sha256(claim_id.encode("utf-8")).hexdigest()


def n_desarrollo(n):
    """Dos tercios de n redondeados al entero mas cercano, solo con enteros."""
    return (4 * n + 3) // 6


def main():
    # AVISO: el reparto ya esta fijado y commiteado antes de medir.
    # Cambiar REGRESION, la formula, el hash o los datos cambia el resultado
    # e invalida lo documentado en docs/evaluation.md. No tocar sin decision
    # explicita.

    with open(ENTRADA, encoding="utf-8") as f:
        casos = json.load(f)

    vistos = set()
    for posicion, caso in enumerate(casos, start=1):
        comprobar_claim_id(caso, posicion)
        comprobar_repetido(caso["claim_id"], vistos)

    # Si falta algun caso de regresion (por ejemplo, tras regenerar los datos)
    # se aborta: el reparto ya no seria el acordado.
    ids = {c["claim_id"] for c in casos}
    faltan = [i for i in REGRESION if i not in ids]
    if faltan:
        raise ValueError(
            f"Casos de regresion que no existen en los datos: {faltan}"
        )

    # El ramo de cada poliza dice que clausulas puede pedir un caso.
    polizas = cargar_json(POLIZAS)
    problemas = problemas_en_polizas(polizas)
    if problemas:
        raise MedicionError("; ".join(problemas))
    ramos = ramo_por_poliza(polizas)

    # grupos: claim_id -> "desarrollo" | "evaluacion" | "regresion".
    # se rellena aqui (regresion) y en el bucle de abajo (los demas).
    # por_estrato: nombre del estrato -> claim_id pendientes de repartir.
    grupos = {}
    por_estrato = defaultdict(list)
    registros = []
    for caso in casos:
        # Se calcula en todos: los de regresion tambien deben ser validos.
        nombre_estrato = estrato(caso)
        comprobar_presente(caso, "policy_id")
        registros.append({
            "claim_id": caso["claim_id"],
            "ramo": ramo_del_caso(caso, ramos),
            "esperadas": caso["clausulas_esperadas"],
        })
        if caso["claim_id"] in REGRESION:
            grupos[caso["claim_id"]] = "regresion"
        else:
            por_estrato[nombre_estrato].append(caso["claim_id"])

    # Con todos los casos leidos, para listar de una vez las que fallan.
    comprobar_clausulas_esperadas(
        {"todos": registros}, cargar_json(CLAUSULAS)
    )

    # Cada estrato se reparte por separado (eso lo hace "estratificado").
    # Ordenar por SHA-256 da un orden que parece aleatorio pero es siempre
    # el mismo.
    # Los primeros `corte` van a desarrollo y el resto a evaluacion.
    # detalle: recuento por estrato, para el JSON y el resumen final.
    detalle = {}
    for nombre in sorted(por_estrato):
        ordenados = sorted(por_estrato[nombre], key=huella)
        corte = n_desarrollo(len(ordenados))
        for claim_id in ordenados[:corte]:
            grupos[claim_id] = "desarrollo"
        for claim_id in ordenados[corte:]:
            grupos[claim_id] = "evaluacion"
        detalle[nombre] = {
            "n": len(ordenados),
            "desarrollo": corte,
            "evaluacion": len(ordenados) - corte,
        }

    # Comprobacion: todos los casos tienen grupo y la suma cuadra.
    # Si el assert falla hay un caso sin repartir y no se escribe nada.
    assert len(grupos) == len(casos), "Algun caso se quedo sin grupo"

    recuentos = {
        g: sum(1 for v in grupos.values() if v == g)
        for g in ("desarrollo", "evaluacion", "regresion")
    }

    # "casos" va ordenado por claim_id para que el archivo sea siempre igual
    # (y git no muestre diferencias falsas)
    resultado = {
        "regla": (
            "Estrato = motivo_abstencion si hay abstencion, "
            "destino_esperado si no. "
            "Orden dentro del estrato: SHA-256 de claim_id, ascendente. "
            "Desarrollo = los primeros (4n + 3) // 6 de cada estrato; "
            "el resto, evaluacion. Casos de regresion apartados."
        ),
        "recuentos": recuentos,
        "estratos": detalle,
        "casos": {k: grupos[k] for k in sorted(grupos)},
    }

    SALIDA.parent.mkdir(exist_ok=True)
    # newline="\n" evita finales de linea CRLF en Windows y diffs falsos.
    with open(SALIDA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("Recuentos:", recuentos)
    for nombre, d in detalle.items():
        print(
            f"  {nombre}: n={d['n']} desarrollo={d['desarrollo']} "
            f"evaluacion={d['evaluacion']}"
        )


if __name__ == "__main__":
    main()
