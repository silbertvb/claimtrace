"""Medida de la recuperacion de ClaimTrace.

Trata a /retrieve como caja negra: no importa nada de app/ (ADR-004) y solo
usa la libreria estandar.

Carga data/reclamaciones.json, data/polizas.json, data/clausulas.json y
evaluation/particion.json, y valida todos los casos antes de hacer ninguna
peticion.

Funciones puras del recall (sin red ni archivos).

El cliente HTTP llama a /retrieve y mide la latencia de cada llamada.

Cada ejecucion mide un grupo (--grupo) y guarda un JSON en
evaluation/resultados/ (o en resultados/prueba/ con --prueba).

Con --barrido calcula, sin llamar a la API, el recall para cada k a
partir del JSON de una ejecucion de desarrollo.
"""

import argparse
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RECLAMACIONES = RAIZ / "data" / "reclamaciones.json"
POLIZAS = RAIZ / "data" / "polizas.json"
CLAUSULAS = RAIZ / "data" / "clausulas.json"
PARTICION = RAIZ / "evaluation" / "particion.json"
RESULTADOS = RAIZ / "evaluation" / "resultados"

# Los tres grupos validos de 'particion.json'. Cualquier otro valor es un error
GRUPOS = ("desarrollo", "evaluacion", "regresion")

URL_RETRIEVE = "http://127.0.0.1:8000/retrieve"
TIMEOUT_S = 120  # tiempo maximo de espera por llamada HTTP, en segundos
K_MAXIMO = 10  # maximo que admite /retrieve; se puede medir menos, pero no mas

# Ramos que acepta /retrieve para una poliza. Copia de RAMOS_POLIZA del
# servicio: esta herramienta no importa nada de app/ (ADR-004).
# Debe seguir siendo una tupla: `in` compara cada elemento con ==. Con un
# texto como "hogar auto" buscaria subcadenas y aceptaria "hog".
RAMOS_POLIZA = ("hogar", "auto")


class MedicionError(Exception):
    """Error de la herramienta de medida: datos o ejecucion no validos."""


def cargar_json(ruta):
    """Lee un archivo JSON en UTF-8."""
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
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
    if not isinstance(policy_id, str) or not policy_id.strip():
        raise ValueError(
            f"{caso['claim_id']}: policy_id debe ser un texto no vacio "
            "o null"
        )
    if policy_id not in ramos:
        raise ValueError(
            f"{caso['claim_id']}: la poliza {policy_id} no existe"
        )
    return ramos[policy_id]


def comprobar_presente(caso, campo):
    """Falla si el caso no tiene el campo."""
    if campo not in caso:
        raise ValueError(f"{caso['claim_id']}: faltan campos: {campo}")


def comprobar_claim_id(caso, posicion):
    """Falla si el caso no es un objeto o no tiene un claim_id valido.

    La usan esta herramienta y evaluation/particionar.py. Sin un id
    valido no se puede nombrar el caso: se da su posicion.
    """
    if not isinstance(caso, dict):
        raise ValueError(f"caso {posicion}: no es un objeto")
    if "claim_id" not in caso:
        raise ValueError(f"caso {posicion}: faltan campos: claim_id")
    claim_id = caso["claim_id"]
    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError(
            f"caso {posicion}: claim_id debe ser un texto no vacio"
        )


def comprobar_repetido(claim_id, vistos):
    """Falla si el claim_id ya habia salido; si no, lo anota en vistos."""
    if claim_id in vistos:
        raise ValueError(f"{claim_id}: claim_id repetido")
    vistos.add(claim_id)


def estrato_del_caso(caso):
    """Estrato del caso: motivo de abstencion o destino esperado.

    La usan esta herramienta y evaluation/particionar.py.
    """
    if caso["esperado_abstencion"]:
        comprobar_presente(caso, "motivo_abstencion")
        motivo = caso["motivo_abstencion"]
        if not isinstance(motivo, str) or not motivo.strip():
            raise ValueError(f"{caso['claim_id']}: abstencion sin motivo")
        return caso["motivo_abstencion"]
    comprobar_presente(caso, "destino_esperado")
    destino = caso["destino_esperado"]
    if not isinstance(destino, str) or not destino.strip():
        raise ValueError(
            f"{caso['claim_id']}: destino_esperado debe ser un texto "
            "no vacio"
        )
    return destino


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


def campos_que_faltan(caso):
    """Campos obligatorios que no estan en el caso, en orden fijo."""
    campos = [
        "claim_id", "policy_id", "texto", "clausulas_esperadas",
        "esperado_abstencion",
    ]
    if isinstance(caso.get("esperado_abstencion"), bool):
        if caso["esperado_abstencion"]:
            campos.append("motivo_abstencion")
        else:
            campos.append("destino_esperado")
    return [campo for campo in campos if campo not in caso]


def motivo_ramo_no_valido(ramo):
    """Explica por que se rechaza un ramo, o None. No decide si vale."""
    if ramo.strip() in RAMOS_POLIZA:
        return "tiene espacios al principio o al final"
    if ramo.strip().lower() in RAMOS_POLIZA:
        return "las mayusculas no coinciden"
    if ramo.strip().lower() == "comun":
        return "comun vale para clausulas, no para polizas"
    return None


def problemas_en_polizas(polizas):
    """Devuelve los problemas de las polizas.

    Forma (lista de objetos), campos ausentes, policy_id que no es un
    texto o esta vacio, policy_id repetido y ramo vacio o que no es uno
    de RAMOS_POLIZA.
    """
    if not isinstance(polizas, list):
        return ["polizas.json: no es una lista"]
    problemas = []
    vistos = set()
    for posicion, poliza in enumerate(polizas, start=1):
        if not isinstance(poliza, dict):
            problemas.append(f"poliza {posicion}: no es un objeto")
            continue
        nombre = poliza.get("policy_id", f"poliza {posicion}")
        faltan = [c for c in ("policy_id", "ramo") if c not in poliza]
        if faltan:
            problemas.append(f"{nombre}: faltan campos: {', '.join(faltan)}")
            continue
        if not isinstance(nombre, str) or not nombre.strip():
            problemas.append(
                f"poliza {posicion}: policy_id debe ser un texto no vacio"
            )
            continue
        if nombre in vistos:
            problemas.append(f"{nombre}: policy_id repetido")
        vistos.add(nombre)
        ramo = poliza["ramo"]
        if not isinstance(ramo, str) or not ramo.strip():
            problemas.append(f"{nombre}: ramo vacio")
        elif ramo not in RAMOS_POLIZA:
            motivo = motivo_ramo_no_valido(ramo)
            problemas.append(
                f"{nombre}: ramo no valido {ramo!r}, debe ser "
                f"exactamente uno de {', '.join(RAMOS_POLIZA)}"
                + (f" ({motivo})" if motivo else "")
            )
    return problemas


def problemas_en_particion(particion):
    """Devuelve los problemas de forma de particion.json."""
    if not isinstance(particion, dict):
        return ["particion.json: no es un objeto"]
    problemas = []
    for campo in ("casos", "estratos"):
        if not isinstance(particion.get(campo), dict):
            problemas.append(
                f"particion.json: falta {campo} o no es un objeto"
            )
    estratos = particion.get("estratos")
    if isinstance(estratos, dict):
        for nombre, detalle in estratos.items():
            if not isinstance(detalle, dict) or "n" not in detalle:
                problemas.append(
                    f"particion.json: el estrato {nombre} no tiene n"
                )
    return problemas


def comprobar_abstencion(caso):
    """Falla si esperado_abstencion no es true ni false."""
    comprobar_presente(caso, "esperado_abstencion")
    if not isinstance(caso["esperado_abstencion"], bool):
        raise ValueError(
            f"{caso['claim_id']}: esperado_abstencion debe ser true o false"
        )


def comprobar_tipos_del_caso(caso):
    """Falla si un campo del caso o su tipo no vale.

    La usan esta herramienta y evaluation/particionar.py.
    """
    claim_id = caso["claim_id"]
    comprobar_presente(caso, "clausulas_esperadas")
    esperadas = caso["clausulas_esperadas"]
    if not isinstance(esperadas, list) or not all(
        isinstance(clausula, str) and clausula.strip()
        for clausula in esperadas
    ):
        raise ValueError(
            f"{claim_id}: clausulas_esperadas debe ser una lista de "
            "textos no vacios"
        )
    comprobar_abstencion(caso)
    comprobar_presente(caso, "texto")
    texto = caso["texto"]
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError(f"{claim_id}: texto debe ser un texto no vacio")


def comprobar_coherencia_abstencion(caso):
    """Falla si algun campo del caso contradice a la abstencion.

    La usan esta herramienta y evaluation/particionar.py.
    """
    claim_id = caso["claim_id"]
    if caso["esperado_abstencion"] and caso["clausulas_esperadas"]:
        raise ValueError(
            f"{claim_id}: con abstencion, clausulas_esperadas debe estar vacia"
        )
    if not caso["esperado_abstencion"] and not caso["clausulas_esperadas"]:
        raise ValueError(
            f"{claim_id}: sin abstencion, clausulas_esperadas no puede "
            "estar vacia"
        )
    destino = caso.get("destino_esperado")
    if caso["esperado_abstencion"] and destino is not None:
        raise ValueError(
            f"{claim_id}: con abstencion, destino_esperado debe ser null"
        )
    motivo = caso.get("motivo_abstencion")
    if not caso["esperado_abstencion"] and motivo is not None:
        raise ValueError(
            f"{claim_id}: sin abstencion, motivo_abstencion debe ser null"
        )


def validar_casos(casos, polizas, particion):
    """Valida todos los casos antes de hacer ninguna peticion.

    Devuelve un diccionario grupo -> lista de registros base (claim_id,
    ramo, estrato, consulta y esperadas). Si hay problemas lanza una sola
    MedicionError: con los de polizas y particion.json o, si esos
    archivos estan bien, con los de todos los casos.
    """
    problemas = problemas_en_polizas(polizas)
    problemas += problemas_en_particion(particion)
    if problemas:
        raise MedicionError("; ".join(problemas))
    if not isinstance(casos, list):
        raise MedicionError("reclamaciones.json: no es una lista")
    ramos = ramo_por_poliza(polizas)
    por_grupo = {grupo: [] for grupo in GRUPOS}
    problemas = []
    vistos = set()
    for posicion, caso in enumerate(casos, start=1):
        if not isinstance(caso, dict):
            problemas.append(f"caso {posicion}: no es un objeto")
            continue
        faltan = campos_que_faltan(caso)
        if faltan:
            nombre = caso.get("claim_id", f"caso {posicion}")
            problemas.append(f"{nombre}: faltan campos: {', '.join(faltan)}")
            continue
        try:
            comprobar_claim_id(caso, posicion)
            comprobar_repetido(caso["claim_id"], vistos)
        except ValueError as error:
            problemas.append(str(error))
            continue
        claim_id = caso["claim_id"]
        grupo = particion["casos"].get(claim_id)
        if not isinstance(grupo, str) or grupo not in por_grupo:
            problemas.append(
                f"{claim_id}: no tiene grupo valido en particion.json"
            )
            continue
        try:
            comprobar_tipos_del_caso(caso)
            ramo = ramo_del_caso(caso, ramos)
            estrato = estrato_del_caso(caso)
            comprobar_coherencia_abstencion(caso)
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


def ramo_por_clausula(clausulas):
    """Diccionario clause_id -> ramo. Falla si clausulas.json no vale."""
    if not isinstance(clausulas, list):
        raise MedicionError("clausulas.json: no es una lista")
    ramos = {}
    for posicion, clausula in enumerate(clausulas, start=1):
        if not isinstance(clausula, dict):
            raise MedicionError(f"clausula {posicion}: no es un objeto")
        clause_id = clausula.get("clause_id")
        ramo = clausula.get("ramo")
        if not all(
            isinstance(valor, str) and valor.strip()
            for valor in (clause_id, ramo)
        ):
            raise MedicionError(
                f"clausula {posicion}: clause_id y ramo deben ser textos "
                "no vacios"
            )
        if clause_id in ramos:
            raise MedicionError(f"{clause_id}: clause_id repetido")
        ramos[clause_id] = ramo
    return ramos


def comprobar_clausulas_esperadas(por_grupo, clausulas):
    """Falla si alguna clausula esperada no se puede recuperar.

    Tiene que existir y, si el caso tiene poliza, ser de su ramo o comun.
    Lista todos los problemas en una sola MedicionError.
    """
    ramos = ramo_por_clausula(clausulas)
    problemas = []
    for registros in por_grupo.values():
        for registro in registros:
            claim_id = registro["claim_id"]
            poliza = registro["ramo"]
            for clause_id in registro["esperadas"]:
                if clause_id not in ramos:
                    problemas.append(
                        f"{claim_id}: la clausula {clause_id} no existe"
                    )
                elif poliza and ramos[clause_id] not in (poliza, "comun"):
                    problemas.append(
                        f"{claim_id}: la clausula {clause_id} es de ramo "
                        f"{ramos[clause_id]} y la poliza es {poliza}"
                    )
    if problemas:
        raise MedicionError("; ".join(problemas))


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


# Recall para cada k de 1 a k_max a partir de una sola lista de devueltas
# (la de k_max). Supone que el top-k es un prefijo del top-k_max, porque la
# busqueda es exacta; se comprueba a mano una vez al medir desarrollo.
def recall_por_k(esperadas, devueltas, k_max):
    """Diccionario k -> recall_en_k, para k de 1 a k_max."""
    if k_max < 1:
        raise ValueError(f"k_max debe ser 1 o mayor, no {k_max}")
    return {
        k: recall_en_k(esperadas, devueltas, k) for k in range(1, k_max + 1)
    }


# Igual que recall_por_k, con los mismos prefijos del top-k_max.
def todas_recuperadas_por_k(esperadas, devueltas, k_max):
    """Diccionario k -> todas_recuperadas, para k de 1 a k_max."""
    if k_max < 1:
        raise ValueError(f"k_max debe ser 1 o mayor, no {k_max}")
    return {
        k: todas_recuperadas(esperadas, devueltas, k)
        for k in range(1, k_max + 1)
    }


def comprobar_respuesta(datos, consulta):
    """Falla si la respuesta no tiene la forma esperada.

    Debe ser un objeto con una lista "evidencias" y devolver la misma
    consulta que se envio, para asegurar que el texto no se altero.
    """
    if not isinstance(datos, dict) or not isinstance(
        datos.get("evidencias"), list
    ):
        raise MedicionError("la respuesta no trae una lista de evidencias")
    if datos.get("consulta") != consulta:
        raise MedicionError("la consulta de la respuesta no coincide")


def llamar_retrieve(consulta, ramo, k, url=URL_RETRIEVE, timeout=TIMEOUT_S):
    """Llama a POST /retrieve y devuelve (respuesta, latencia_ms).

    Cualquier fallo (API apagada, 422, 503, tiempo agotado, conexion cortada,
    o respuesta que no es JSON) se convierte en MedicionError.
    Ignora los proxies del sistema: la API es local.
    """
    cuerpo = json.dumps({"consulta": consulta, "ramo": ramo, "k": k})
    try:
        peticion = urllib.request.Request(
            url,
            data=cuerpo.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    except ValueError as error:
        raise MedicionError(f"No se puede llamar a {url}: {error}") from error
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    inicio = time.perf_counter()
    try:
        with abridor.open(peticion, timeout=timeout) as respuesta:
            bruto = respuesta.read()
        latencia_ms = (time.perf_counter() - inicio) * 1000
        datos = json.loads(bruto.decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            detalle = error.read().decode("utf-8", errors="replace")[:300]
        except (OSError, http.client.HTTPException) as fallo:
            # Leer el detalle tambien usa la red y puede fallar.
            detalle = f"(no se pudo leer el detalle: {fallo})"
        raise MedicionError(
            f"/retrieve respondio {error.code}: {detalle}"
        ) from error
    except (OSError, http.client.HTTPException) as error:
        # URLError, TimeoutError, ConnectionError son OSError.
        # urllib no envuelve en URLError los fallos al leer la respuesta, y
        # HTTPException (lectura corta, cierre) no es un OSError.
        raise MedicionError(f"No se puede llamar a {url}: {error}") from error
    except ValueError as error:
        raise MedicionError(f"La respuesta no es JSON: {error}") from error
    comprobar_respuesta(datos, consulta)
    return datos, latencia_ms


def fuentes_devueltas(respuesta):
    """Lista de source_id de la respuesta, en orden de relevancia."""
    try:
        fuentes = [e["source_id"] for e in respuesta["evidencias"]]
    except (KeyError, TypeError) as error:
        raise MedicionError("una evidencia no tiene source_id") from error
    if not all(isinstance(f, str) and f.strip() for f in fuentes):
        raise MedicionError(
            "el source_id de una evidencia debe ser un texto no vacio"
        )
    return fuentes


def incumplimientos_filtro(respuesta, ramo):
    """Lista de problemas del filtro de ramo en la respuesta.

    El filtro aplicado debe ser el ramo del caso y "comun", y cada
    evidencia debe ser de uno de esos dos ramos. Lista vacia si todo
    es correcto. Lanza MedicionError si el filtro o los metadatos no
    tienen la forma esperada.
    """
    permitidos = {ramo, "comun"}
    problemas = []
    filtro = respuesta.get("filtro_aplicado")
    if not isinstance(filtro, dict):
        raise MedicionError("filtro_aplicado no tiene la forma esperada")
    campo = filtro.get("campo")
    valores = filtro.get("valores")
    if (
        not isinstance(campo, str)
        or not isinstance(valores, list)
        or not all(isinstance(v, str) for v in valores)
    ):
        raise MedicionError("filtro_aplicado no tiene la forma esperada")
    if campo != "ramo" or set(valores) != permitidos:
        problemas.append(f"filtro_aplicado inesperado: {filtro}")
    for evidencia in respuesta["evidencias"]:
        metadatos = evidencia.get("metadatos")
        if not isinstance(metadatos, dict) or (
            "ramo" in metadatos and not isinstance(metadatos["ramo"], str)
        ):
            raise MedicionError(
                "los metadatos de una evidencia no tienen la forma esperada"
            )
        ramo_evidencia = metadatos.get("ramo")
        if ramo_evidencia not in permitidos:
            problemas.append(
                f"{evidencia.get('source_id')}: ramo {ramo_evidencia!r} "
                "fuera del filtro"
            )
    return problemas


def parsear_argumentos(argv=None):
    """Lee y valida los argumentos de la linea de comandos.

    Un argumento no valido termina con codigo 2 (lo decide argparse).
    """
    parser = argparse.ArgumentParser(
        description="Mide la recuperacion de /retrieve sobre un grupo."
    )
    parser.add_argument("--grupo", choices=GRUPOS)
    parser.add_argument(
        "--k",
        type=int,
        help=f"k de la medida, de 1 a {K_MAXIMO}; obligatorio salvo en "
        "desarrollo, donde vale por defecto el maximo",
    )
    parser.add_argument(
        "--prueba",
        action="store_true",
        help="guarda el JSON en resultados/prueba/ (no vale con evaluacion)",
    )
    parser.add_argument(
        "--barrido",
        metavar="ARCHIVO",
        help="calcula el recall para cada k a partir del JSON de una "
        "ejecucion de desarrollo, sin llamar a la API",
    )
    args = parser.parse_args(argv)
    if args.barrido is not None:
        if args.grupo or args.k is not None or args.prueba:
            parser.error(
                "--barrido no se combina con --grupo, --k ni --prueba"
            )
        return args
    if args.grupo is None:
        parser.error("--grupo es obligatorio salvo con --barrido")
    if args.k is None:
        if args.grupo != "desarrollo":
            parser.error(f"--k es obligatorio con --grupo {args.grupo}")
        args.k = K_MAXIMO
    if not 1 <= args.k <= K_MAXIMO:
        parser.error(f"--k debe estar entre 1 y {K_MAXIMO}")
    if args.prueba and args.grupo == "evaluacion":
        parser.error("--prueba no se admite con --grupo evaluacion")
    return args


def comprobar_hay_casos(grupo, registros):
    """Falla si ningun caso del grupo se puede consultar."""
    if not any(r["ramo"] is not None for r in registros):
        raise MedicionError(
            f"el grupo {grupo} no tiene casos con poliza que consultar"
        )


def comprobar_evaluacion_unica(grupo, carpeta):
    """Impide una segunda ejecucion oficial de evaluacion."""
    if grupo != "evaluacion":
        return
    previos = sorted(carpeta.glob("evaluacion-*.json"))
    if previos:
        raise MedicionError(
            f"ya existe {previos[0].name}: la evaluacion se ejecuta "
            "una sola vez"
        )


def consultar_caso(registro, url=URL_RETRIEVE):
    """Consulta un caso con el k maximo y devuelve su resultado."""
    datos, latencia_ms = llamar_retrieve(
        registro["consulta"], registro["ramo"], K_MAXIMO, url=url
    )
    # /retrieve devuelve las k mejores, tambien cuando marque un umbral
    # (ADR-004, D8a): una lista vacia significa que algo esta roto. Si el
    # Bloque 5 cambia eso, revisar esta regla.
    if not fuentes_devueltas(datos):
        raise MedicionError("/retrieve no ha devuelto ninguna evidencia")
    # Antes de leer los metadatos: aqui se comprueba su forma.
    incumplimientos = incumplimientos_filtro(datos, registro["ramo"])
    evidencias = [
        {
            "source_id": e["source_id"],
            "relevancia": e.get("relevancia"),
            "supera_umbral": e.get("supera_umbral"),
            "hash_contenido": e.get("hash_contenido"),
            "ramo": e["metadatos"].get("ramo"),
        }
        for e in datos["evidencias"]
    ]
    return {
        "claim_id": registro["claim_id"],
        "ramo": registro["ramo"],
        "estrato": registro["estrato"],
        "consulta": registro["consulta"],
        "esperadas": registro["esperadas"],
        "latencia_ms": round(latencia_ms, 1),
        "incumplimientos_filtro": incumplimientos,
        "evidencias": evidencias,
    }


def ejecutar_grupo(registros, url=URL_RETRIEVE):
    """Consulta los casos con poliza y devuelve (resultados, omitidos)."""
    resultados = []
    omitidos = []
    for registro in registros:
        if registro["ramo"] is None:
            omitidos.append(
                {"claim_id": registro["claim_id"], "motivo": "sin poliza"}
            )
            continue
        resultados.append(consultar_caso(registro, url))
    return resultados, omitidos


def resumen_de_resultados(grupo, k, resultados):
    """Resumen de una ejecucion, medido en los k primeros de cada caso.

    Los casos sin esperadas se consultan pero no entran en el recall. La
    latencia media y la maxima no cuentan la primera llamada, que crea el
    recuperador.
    """
    recalls = []
    completos = 0
    fallos = []
    for r in resultados:
        if not r["esperadas"]:
            continue
        devueltas = [e["source_id"] for e in r["evidencias"]]
        recalls.append(recall_en_k(r["esperadas"], devueltas, k))
        if todas_recuperadas(r["esperadas"], devueltas, k):
            completos += 1
        elif grupo == "regresion":
            fallos.append(r["claim_id"])
    resto = [r["latencia_ms"] for r in resultados[1:]]
    return {
        "k": k,
        "consultados": len(resultados),
        "medibles": len(recalls),
        "recall_medio": round(sum(recalls) / len(recalls), 4)
        if recalls
        else None,
        "todas_recuperadas": completos,
        "casos_con_incumplimientos_filtro": sum(
            1 for r in resultados if r["incumplimientos_filtro"]
        ),
        "fallos_regresion": fallos if grupo == "regresion" else None,
        "latencia_media_ms": round(sum(resto) / len(resto), 1)
        if resto
        else None,
        "latencia_max_ms": max(resto) if resto else None,
    }


def construir_salida(grupo, k, prueba, ahora, url, resultados, omitidos):
    """Diccionario que se guarda como JSON de la ejecucion."""
    return {
        "ejecucion": {
            "grupo": grupo,
            "k": k,
            "k_pedido": K_MAXIMO,
            "prueba": prueba,
            "fecha_utc": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "url": url,
            "latencia_primera_ms": (
                resultados[0]["latencia_ms"] if resultados else None
            ),
        },
        "omitidos": omitidos,
        "resumen": resumen_de_resultados(grupo, k, resultados),
        "casos": resultados,
    }


def escribir_salida(salida, carpeta, nombre):
    """Escribe el JSON en UTF-8 con LF; falla si el archivo ya existe."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    try:
        with open(ruta, "x", encoding="utf-8", newline="\n") as f:
            json.dump(salida, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except OSError as error:
        raise MedicionError(f"No se puede escribir {ruta}: {error}") from error
    return ruta


def mostrar_resumen(grupo, salida, ruta):
    """Imprime el resumen de la ejecucion."""
    resumen = salida["resumen"]
    omitidos = salida["omitidos"]
    print(
        f"{grupo} (k={resumen['k']}): consultados={resumen['consultados']} "
        f"omitidos={len(omitidos)} medibles={resumen['medibles']}"
    )
    if omitidos:
        print("  sin poliza, omitidos: " + ", ".join(
            o["claim_id"] for o in omitidos
        ))
    print(
        f"  recall medio: {resumen['recall_medio']} | todas recuperadas: "
        f"{resumen['todas_recuperadas']}/{resumen['medibles']}"
    )
    print(
        "  casos con incumplimientos del filtro: "
        f"{resumen['casos_con_incumplimientos_filtro']}"
    )
    if resumen["fallos_regresion"] is not None:
        print(f"  fallos de regresion: {resumen['fallos_regresion']}")
    print(
        f"  latencia: primera={salida['ejecucion']['latencia_primera_ms']}"
        f" ms, media={resumen['latencia_media_ms']} ms, "
        f"max={resumen['latencia_max_ms']} ms (sin la primera)"
    )
    print(f"  guardado en: {ruta}")


def calcular_barrido(resultados, k_max):
    """Recall medio y casos completos para cada k de 1 a k_max.

    Solo cuentan los casos con esperadas. Devuelve un diccionario con los
    casos medibles, una fila por k y los casos con recall menor que 1 en
    k_max.
    """
    medibles = [r for r in resultados if r["esperadas"]]
    if not medibles:
        raise MedicionError("el JSON no tiene casos con esperadas")
    por_caso = []
    for r in medibles:
        devueltas = [e["source_id"] for e in r["evidencias"]]
        por_caso.append((
            r["claim_id"],
            recall_por_k(r["esperadas"], devueltas, k_max),
            todas_recuperadas_por_k(r["esperadas"], devueltas, k_max),
        ))
    filas = []
    for k in range(1, k_max + 1):
        filas.append({
            "k": k,
            "recall_medio": sum(rec[k] for _, rec, _ in por_caso)
            / len(por_caso),
            "completos": sum(1 for _, _, todas in por_caso if todas[k]),
        })
    incompletos = [
        (claim_id, rec[k_max]) for claim_id, rec, _ in por_caso
        if rec[k_max] < 1
    ]
    return {
        "medibles": len(por_caso),
        "filas": filas,
        "incompletos": incompletos,
    }


def barrido_de_archivo(ruta):
    """Calcula el barrido de k a partir del JSON de una ejecucion.

    Solo se admite el grupo desarrollo: el barrido sirve para elegir el k
    y no debe hacerse sobre los casos de evaluacion.
    """
    datos = cargar_json(ruta)
    try:
        grupo = datos["ejecucion"]["grupo"]
        k_max = datos["ejecucion"]["k_pedido"]
        if grupo != "desarrollo":
            raise MedicionError(
                f"el barrido solo se hace sobre desarrollo, no sobre {grupo}"
            )
        return calcular_barrido(datos["casos"], k_max)
    except (KeyError, TypeError, ValueError) as error:
        raise MedicionError(
            f"{ruta} no tiene el formato de una ejecucion: {error!r}"
        ) from error


def mostrar_barrido(nombre, barrido):
    """Imprime la tabla del barrido de k."""
    n = barrido["medibles"]
    print(f"Barrido de k sobre {nombre} ({n} casos medibles)")
    print("   k  recall medio  todas recuperadas")
    for fila in barrido["filas"]:
        print(
            f"{fila['k']:>4}  {fila['recall_medio']:>12.4f}  "
            f"{fila['completos']:>9}/{n}"
        )
    k_max = barrido["filas"][-1]["k"]
    if barrido["incompletos"]:
        casos = ", ".join(
            f"{claim_id} ({recall:.2f})"
            for claim_id, recall in barrido["incompletos"]
        )
        print(f"Con recall menor que 1 en k={k_max}: {casos}")
    else:
        print(f"Todos los casos llegan a recall 1 en k={k_max}")


# Codigos de salida: 0 si todo es correcto; 1 si hay un error de medida o si
# la medida termina con incumplimientos (el mensaje de stderr los
# distingue); 2 si los argumentos no son validos (lo decide argparse).
def main():
    args = parsear_argumentos()
    if args.barrido is not None:
        try:
            barrido = barrido_de_archivo(args.barrido)
        except MedicionError as error:
            print(f"Error: {error}", file=sys.stderr)
            sys.exit(1)
        mostrar_barrido(Path(args.barrido).name, barrido)
        return
    carpeta = RESULTADOS / "prueba" if args.prueba else RESULTADOS
    try:
        casos, polizas, particion = cargar_datos()
        por_grupo = validar_casos(casos, polizas, particion)
        comprobar_clausulas_esperadas(por_grupo, cargar_json(CLAUSULAS))
        comprobar_hay_casos(args.grupo, por_grupo[args.grupo])
        comprobar_evaluacion_unica(args.grupo, carpeta)
        ahora = datetime.now(timezone.utc)
        resultados, omitidos = ejecutar_grupo(por_grupo[args.grupo])
        salida = construir_salida(
            args.grupo, args.k, args.prueba, ahora, URL_RETRIEVE,
            resultados, omitidos,
        )
        nombre = f"{args.grupo}-{ahora.strftime('%Y%m%dT%H%M%SZ')}.json"
        ruta = escribir_salida(salida, carpeta, nombre)
    except MedicionError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    mostrar_resumen(args.grupo, salida, ruta)
    resumen = salida["resumen"]
    if (
        resumen["casos_con_incumplimientos_filtro"]
        or resumen["fallos_regresion"]
    ):
        print("Incumplimientos: revisa el resumen y el JSON.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
