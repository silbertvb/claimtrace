# Arquitectura de ClaimTrace

Estado (5 dic 2026): Bloques 1 a 3 cerrados; Bloque 4 (RAG) en curso, con la
recuperación implementada y medida. Los elementos punteados están previstos y
aún no se han construido. Las fechas de cada decisión constan en el CHANGELOG
y en los ADR.

## Servicios

```mermaid
flowchart LR
    usuario["Reclamación<br/>(formulario simulado)"]
    n8n["n8n<br/>capa de entrada<br/>(Bloque 8, pendiente)"]
    api["api<br/>FastAPI · puerto 8000"]
    db[("db<br/>Postgres + pgvector<br/>puerto 5432")]
    evaluacion["evaluation/<br/>caja negra por HTTP<br/>(desde el Bloque 4)"]
    openai["OpenAI<br/>embeddings (externo)"]

    usuario -.-> n8n
    n8n -.-> api
    api --> db
    api --> openai
    evaluacion --> api
```

| Servicio | Función | Puerto en tu máquina | Puerto interno |
|---|---|---|---|
| `db` | Postgres 16 con pgvector: cláusulas indexadas, bitácora de indexaciones y registro de migraciones. El registro de auditoría llega en el Bloque 7 | 5433 (`POSTGRES_HOST_PORT`) | 5432 |
| `api` | Agente, RAG y LangGraph (Python). Por ahora expone `/health` y `/retrieve` | 8000 (`API_PORT`) | 8000 |
| `n8n` | Capa de entrada (Bloque 8, pendiente) | 5678 (`N8N_PORT`) | 5678 |

Los puertos se publican solo en `127.0.0.1`. Dentro de la red de Docker, `api`
llega a la base por el nombre del servicio (`db`) y el puerto interno (5432).

## Decisiones

- Base vectorial: pgvector, ver [ADR-001](decisions/001-vector-db.md).
- Formato de los datos de prueba y criterios de etiquetado, ver [ADR-002](decisions/002-test-data-format.md).
- Núcleo genérico y capa de seguros, ver [ADR-003](decisions/003-generic-core.md).
- Decisiones de recuperación del Bloque 4 (RAG), ver [ADR-004](decisions/004-rag-retrieval.md).
- Índice completo de decisiones: [docs/decisions](decisions/README.md).

## Reglas de arquitectura

Fijadas entre el 9 oct y el 4 nov 2026 (el detalle de cada una está en el ADR o en el CHANGELOG).

- **n8n y LangGraph.** Toda decisión y escalado viven en LangGraph y se registran
  en la auditoría. n8n solo transporta: entrada (recibir la reclamación y llamar a
  la API) y salida (notificar lo que la API ya decidió). n8n no lleva umbrales ni
  reglas de negocio.
- **Propuesta y ejecución.** El agente solo propone: devuelve un destino (o una
  abstención), las cláusulas que lo respaldan y su confianza. Ninguna acción con
  efecto (cerrar una reclamación, enrutarla, notificar al cliente) se ejecuta
  sin una aprobación registrada de una persona. La ejecución la hace una capa
  autorizada, distinta del agente, que guarda quién aprobó, cuándo y qué. Cerrar
  una reclamación exige el rol de supervisor. Se implementa en los Bloques 6 y
  7; hasta entonces es una regla de diseño y el código aún no la cumple.
- **Seguridad desde el origen del riesgo.** Cada control se construye en el
  bloque donde aparece el riesgo. Los controles de infraestructura (secretos,
  puertos, usuario del contenedor) vienen del Bloque 2. Desde el Bloque 4, el
  texto recuperado y el texto del cliente son datos, nunca instrucciones, y una
  cita solo es válida si su `clause_id` existe y fue recuperado. Las pruebas
  adversarias usan un conjunto propio, separado de los 33 casos etiquetados; se
  miden en el Bloque 7 y se ejecutan de forma automática en el 10. No se
  promete seguridad de producción: el README dirá qué amenazas se prueban y
  cuáles no.
- **Núcleo genérico.** Evidence, Decision, Approval, AuditEvent, Agent y AgentRun
  no llevan campos de seguros. Lo propio del dominio (póliza, importe, ramo) va en
  los datos de la reclamación y en metadatos. No se crea ninguna abstracción sin
  un segundo caso que la justifique.
- **Evaluación.** El código vive en `evaluation/`, fuera de `services/api/`, y
  trata al sistema como caja negra por HTTP. Un bloque no se cierra sin su medida
  (recuperación en el 4, enrutado y abstención en el 5, escalado y override en el
  7, ejecución automática en el 10).
- **Alcance del MVP.** Decide a qué equipo va cada reclamación de cliente
  (enrutado) o se abstiene. No tramita siniestros. La decisión de cobertura y la
  ingesta de PDF son ampliaciones posteriores a la Fase 3 del Roadmap.
- **Estructura del repositorio.** Cada servicio que se ejecuta en un contenedor
  vive en `services/<nombre>/` (`api`, `db` y, en el Bloque 8, `n8n`). Lo que no
  es un servicio va fuera: `scripts/` (utilidades), `evaluation/` (medidas) y
  `data/` (datos de prueba).
- **Capas de la API.** El código de la API vive en `services/api/app/`. El
  núcleo genérico (`core/`) nunca importa de la capa de seguros (`seguros/`); la
  de seguros sí puede importar del núcleo. La capa HTTP (`api/`) importa de las
  dos. Las carpetas se crean cuando reciben su primer archivo.
- **Datos de prueba y contenedor.** `data/` se monta en la API en solo lectura
  (`./data:/data:ro`, con `DATA_DIR=/data`) y la indexación se ejecuta dentro
  del contenedor, con el código en `services/api/app/`. La evaluación
  (`evaluation/`) y el generador (`scripts/generar_datos.py`) se ejecutan en el
  equipo, sin cambios. Decidido el 12 oct 2026; el montaje ya consta en el
  compose.
- **Pruebas.** Las pruebas del código viven en `services/api/tests/`. Las
  medidas de calidad (`evaluation/`) no importan nada de `app/`: solo hablan
  con la API por HTTP.
- **Idioma de los nombres.** Código y archivos de infraestructura, en inglés
  (`app/core/`, `docker-compose.yml`). La capa de seguros y los datos del
  dominio, en español (`app/seguros/`, `clausulas.json`). Los scripts de
  `scripts/` y las herramientas de `evaluation/` llevan nombre en español
  (`generar_datos.py`, `particionar.py`), igual que sus archivos de datos
  (`particion.json`). Aclarado el 4 nov 2026. Los documentos y los
  comentarios están en español; los mensajes de commit, en inglés. Convención del
  21 nov: los identificadores nuevos del núcleo van en inglés; el núcleo anterior
  (`ErrorEmbeddings`, `ErrorMigracion`...) se renombrará antes de cerrar el
  Bloque 4.
- **Una sola versión de Python (ADR-004).** La de referencia es la del
  `Dockerfile` (hoy 3.13). El `.venv` local usa la misma versión menor; el
  parche puede diferir. Si cambia una, cambia la otra en el mismo commit.
  Las dependencias directas se fijan con versión exacta.
- **Puertos y adaptadores (ADR-004).** Un puerto se justifica si oculta un
  sistema externo y se necesita un falso para probar; el falso cuenta como
  segundo caso. La regla de «ninguna abstracción sin segundo caso» del núcleo
  genérico se refiere a abstracciones de dominio (segundo dominio), no a estos
  puertos.

## Glosario

Términos tal como se usan en este proyecto.

| Término | Significado en ClaimTrace |
|---|---|
| Reclamación | Queja de un cliente sobre un cobro, un recibo o una baja de póliza. Es lo que entra al sistema (`CLM-nnnn`). La entidad `Claim` del código y del Roadmap corresponde a esto. |
| Siniestro | Hecho dañoso (robo, incendio, accidente) por el que el asegurado pide una prestación a su póliza. ClaimTrace **no lo tramita**; el robo en la vivienda está fuera de alcance. |
| Triage | Clasificar la reclamación y proponer su destino, con las cláusulas que lo justifican. |
| Enrutado | Elegir el equipo de destino: `atencion_cliente`, `reclamaciones_formales`, `fraude` o `compliance_revision`. |
| Abstención | Cuando faltan datos obligatorios o no hay cláusula relevante, el agente no decide y escala a una persona. |
| Cobertura | Decidir si una póliza cubre un siniestro. No es parte del MVP: ampliación posterior a la Fase 3. |

## Datos de prueba

> **Todos los datos de este proyecto son ficticios.** VERÉGIDA Seguros S.A., sus cláusulas, pólizas, reclamaciones y usuarios no corresponden a ninguna empresa ni persona real. Las cifras del caso son hipótesis de trabajo.

El dominio de estos datos es el de **seguros**: pertenecen a la capa de seguros y no al núcleo genérico (ADR-003). Los nombres de las etiquetas no se cambian en los JSON; su correspondencia con los campos genéricos de la decisión (`outcome`, `evidence_ids`, `abstained`, `abstain_reason`, `missing_fields`) está en el ADR-003 y la traducción se hace al cargarlos.

### Hipótesis del caso (ficticias)

- Unas 4.000 reclamaciones al mes.
- Unas 800 horas al mes de triage manual.
- Un 12 % de reclamaciones mal enrutadas.

Son supuestos de partida para dimensionar el caso, no datos medidos ni procedentes de un cliente real. Las métricas de evaluación del proyecto (recuperación, enrutado y abstención) no dependen de ellas y se calculan solo sobre los 33 casos etiquetados.

### Formato

JSON, un archivo por entidad en `data/`. Los campos vacíos se escriben como `null`, de modo que los datos cargan directamente en Postgres en el Bloque 4.

| Archivo | Contenido | Cómo se genera |
|---|---|---|
| `clausulas.json` | 42 cláusulas de 6 documentos | Fijo (no lo genera el script) |
| `reclamaciones.json` | 33 reclamaciones etiquetadas | Fijo (no lo genera el script) |
| `polizas.json` | 24 pólizas | `scripts/generar_datos.py` |
| `usuarios.json` | 3 usuarios sintéticos, sin contraseñas | `scripts/generar_datos.py` |

`data/` contiene solo datos; el código que los genera y valida vive en `scripts/`.

### Convención de IDs

| Entidad | Formato | Ejemplo |
|---|---|---|
| Cláusula | `VRG-{CG\|POL}-{HOG\|AUTO\|DEV\|CAN\|FRA\|REC}-{n.m}` | `VRG-CG-HOG-6.1` |
| Póliza | `VRG-PLZ-{nnnn}` | `VRG-PLZ-0001` |
| Reclamación | `CLM-{nnnn}` | `CLM-0001` |
| Usuario | `USR-{nnn}` | `USR-001` |

Significado del ID de cláusula:

| Parte | Sigla | Significado |
|---|---|---|
| Tipo de documento | `CG` | Condiciones generales |
| | `POL` | Política interna |
| Materia | `HOG` | Seguro de hogar |
| | `AUTO` | Seguro de auto |
| | `DEV` | Devoluciones |
| | `CAN` | Cancelación |
| | `FRA` | Fraude |
| | `REC` | Reclamaciones formales |
| Número | `n.m` | Sección y apartado |

El ID de cláusula es el contrato con los bloques de RAG y de auditoría: no se cambia sin motivo.

### Corpus de cláusulas

| Documento | Ramo | Cláusulas |
|---|---|---|
| `cg_hogar` | hogar | 10 |
| `cg_auto` | auto | 9 |
| `pol_devoluciones` | comun | 8 |
| `pol_cancelacion` | comun | 5 |
| `pol_fraude` | comun | 5 |
| `pol_reclamaciones` | comun | 5 |

Campos de cada cláusula: `clause_id`, `documento`, `ramo`, `titulo`, `texto`.

**Reglas de enrutado que el corpus fija** (todas las cifras son ficticias):

| Destino | Cuándo | Cláusulas |
|---|---|---|
| `atencion_cliente` | Cobro indebido de hasta 150 €; impugnación de recibo en primera instancia; baja a petición del tomador | `VRG-POL-DEV-2.1`, `VRG-POL-DEV-4.1`, `VRG-POL-CAN-1.1` |
| `reclamaciones_formales` | Cobro indebido entre 150 € y 1.000 €; cliente no conforme con la respuesta o que reclama de nuevo; baja por impago que el cliente rebate | `VRG-POL-DEV-2.2`, `VRG-POL-DEV-4.2`, `VRG-POL-CAN-2.2`, `VRG-POL-REC-1.1` |
| `fraude` | Cobro por póliza no contratada; cambio de IBAN o de datos no autorizado; baja que el titular niega haber pedido | `VRG-POL-FRA-3.1`, `VRG-POL-FRA-3.2`, más `VRG-POL-FRA-2.1` |
| `compliance_revision` | Cobro indebido de más de 1.000 €; amenaza de acciones legales o queja ante el supervisor; baja con siniestro abierto | `VRG-POL-DEV-2.3`, `VRG-POL-REC-2.2`, `VRG-POL-CAN-3.1` |

**Criterios para etiquetar las cláusulas esperadas** (se citan las que justifican el destino y ninguna más):

- **Fraude:** la cláusula específica (`FRA-3.1` si la póliza no es del cliente, `FRA-3.2` si niega un cambio o una baja) más `FRA-2.1`, que manda el caso al equipo de fraude. `FRA-1.1` es la definición general y no se cita.
- **Cobros posteriores a la baja:** `DEV-3.2` en los casos de tipo `cobro_indebido` y `CAN-2.1` en los de tipo `cancelacion_poliza`.
- **Un solo disparador por caso:** si un texto activa dos reglas con destinos distintos, el corpus no dice cuál prevalece. Por eso cada texto activa solo una (por ejemplo, la amenaza al supervisor en `CLM-0019`).

**Temas que el corpus deja fuera a propósito** (para los casos de `sin_clausula_relevante`):

- Recargos por pago fraccionado.
- Venta del vehículo y devolución proporcional de la prima.

El robo en la vivienda también queda fuera del alcance del proyecto.

### Pólizas (`polizas.json`)

| Campo | Ejemplo | Notas |
|---|---|---|
| `policy_id` | `VRG-PLZ-0001` | |
| `ramo` | `hogar` / `auto` | |
| `estado` | `activa` / `cancelada` | |
| `prima_mensual` | `42.50` | Prima base mensual, sin descuento por alarma. Fija en las pólizas con recibos en reclamaciones; con semilla en las demás |
| `fecha_alta` | `2024-03-01` | |
| `alarma_asociada` | `true` / `false` / `null` | Solo en Hogar; `null` en Auto |

**Reparto fijo de las 24 pólizas** (la fecha de alta sale de un generador con semilla fija; la prima, solo en las pólizas sin prima fija):

| Pólizas | Ramo | `alarma_asociada` |
|---|---|---|
| `0001` a `0012` | hogar | `true` en las impares y `false` en las pares (6 y 6) |
| `0013` a `0024` | auto | `null` |

Pólizas con `estado: cancelada`: `VRG-PLZ-0008` (Hogar), `VRG-PLZ-0016` y `VRG-PLZ-0022` (Auto). El resto están `activa`. Una póliza cancelada solo aparece en reclamaciones que citan `VRG-POL-DEV-3.2`, `VRG-POL-CAN-2.1` o `VRG-POL-CAN-3.2`.

El día de cargo del recibo es el 5 en Hogar y el 10 en Auto.

### Reclamaciones (`reclamaciones.json`)

| Campo | Ejemplo | Para qué sirve |
|---|---|---|
| `claim_id` | `CLM-0001` | Identificador |
| `tipo` | `cobro_indebido` / `disputa_recibo` / `cancelacion_poliza` / `otro` | `otro` solo en el caso de tipo no reconocible |
| `texto` | Mensaje del cliente | Lo que lee el agente |
| `policy_id`, `importe`, `fecha` | o `null` | Datos de la regla de abstención. `policy_id` es `null` solo en `CLM-0010` y `CLM-0029` (`campo_ausente`) y en `CLM-0033` (`tipo_no_reconocible`) |
| `destino_esperado` | `atencion_cliente`, `reclamaciones_formales`, `fraude`, `compliance_revision` | Etiqueta para medir el enrutamiento. `null` si hay abstención |
| `esperado_abstencion` | `true` / `false` | Si el agente debe parar y escalar |
| `motivo_abstencion` | `campo_ausente` / `sin_clausula_relevante` / `tipo_no_reconocible` / `null` | Criterio verificable |
| `campos_faltantes` | `["importe"]` | Solo con `campo_ausente`; si no, `[]` |
| `clausulas_esperadas` | `["VRG-POL-DEV-2.1"]` | Etiqueta para medir las citas. `[]` si hay abstención |

El `ramo` de la reclamación no se guarda: se deduce de la póliza.

**Campos requeridos por tipo** (los que, si faltan, obligan a abstenerse):

| Tipo | Campos requeridos | Qué es `fecha` |
|---|---|---|
| `cobro_indebido` | `policy_id`, `importe`, `fecha` | Fecha del cargo |
| `disputa_recibo` | `policy_id`, `importe`, `fecha` | Fecha del recibo |
| `cancelacion_poliza` | `policy_id`, `fecha` | La fecha que da el cliente: la de la solicitud, la del aviso recibido o la de la baja pedida. `importe` es opcional |

**Regla de la fecha del recibo:** si el texto solo da el mes ("el recibo de agosto"), el día se completa con el día de cargo del ramo (5 en Hogar, 10 en Auto). Si el texto no da ni el mes ("el último recibo"), la `fecha` falta y el caso es de abstención por `campo_ausente`.

**Coherencia de los datos:** una póliza nunca tiene dos recibos del mismo mes con importes distintos. Las 24 pólizas aparecen en alguna reclamación y, cuando una aparece en dos, los relatos son compatibles (`VRG-PLZ-0022`, la póliza cancelada de Auto, solo la usa `CLM-0024`).

**Reparto de los 33 casos:**

| Grupo | Casos | Notas |
|---|---|---|
| Cobro indebido | `CLM-0001` a `0010` | 8 completos y 2 incompletos |
| Disputa de recibo | `CLM-0011` a `0020` | 8 completos y 2 incompletos |
| Cancelación de póliza | `CLM-0021` a `0030` | 8 completos y 2 incompletos |
| Sin cláusula relevante | `CLM-0031`, `CLM-0032` | Recargo por pago fraccionado; venta del vehículo |
| Tipo no reconocible | `CLM-0033` | Tipo `otro` |

Destinos de los 24 casos completos: 12 `atencion_cliente`, 5 `reclamaciones_formales`, 4 `fraude` y 3 `compliance_revision`. Hay 9 casos con abstención esperada (6 `campo_ausente`, 2 `sin_clausula_relevante`, 1 `tipo_no_reconocible`).

### Casos con alarma (cruce póliza + cláusula)

La cláusula `VRG-CG-HOG-6.1` concede un 8 % de descuento si la póliza tiene alarma conectada registrada. Las reclamaciones `CLM-0011`, `CLM-0012` y `CLM-0016` son de pólizas con alarma (el descuento debe aplicarse) y `CLM-0013` es de una póliza sin alarma (no aplica). Una póliza de Auto nunca debe recibir esa cláusula, lo que también prueba el filtro por `ramo`.

### Generador y validación (`scripts/generar_datos.py`)

```powershell
python scripts/generar_datos.py
```

Genera `polizas.json` y `usuarios.json` con la semilla 2026 (misma semilla, mismos datos) y, **antes de guardar**, valida la coherencia de los cuatro archivos con 12 comprobaciones: importe de `CLM-0004` (12 veces la prima de su póliza), fecha de la reclamación no anterior al alta (el mismo día cuenta como cubierto), `policy_id` y cláusulas existentes, destino y abstención coherentes, totales (33 casos y 9 abstenciones), combinación de cláusulas de fraude, pólizas canceladas, ramo de las cláusulas, recibos duplicados, campos requeridos e importe y mes presentes en el texto. Si alguna falla, muestra todos los errores, no guarda nada y termina con código 1.

### Usuarios sintéticos (`usuarios.json`)

| Campo | Ejemplo | Notas |
|---|---|---|
| `usuario_id` | `USR-001` | |
| `username` | `analista1` | |
| `rol` | `analista` / `supervisor` | 2 analistas y 1 supervisor; sin rol de administrador |

Sin contraseñas ni hashes en `data/`. Las credenciales de prueba se generan al sembrar la base, desde variables de entorno.

## Deuda de dominio

Lista de lo propio de seguros que se cuele en una pieza del núcleo genérico
(ADR-003). Cada entrada: qué es, dónde está y qué habría que hacer. Será la lista
de trabajo de la Fase 5 del Roadmap.

Estado a 5 dic 2026: el núcleo ya existe (`app/core/`). Entradas:

| Qué | Dónde | Qué habría que hacer |
|---|---|---|
| El adaptador pgvector consulta una tabla con nombre del dominio (`clausulas`) | `app/core/pgvector_retriever.py` (consulta de modelos y consulta de búsqueda) | Pasar el nombre de la tabla como parámetro del adaptador, o darle un nombre genérico con una migración |