# Evaluación

Estado (5 dic 2026): **recuperación medida** (Bloque 4, RAG); el resto de bloques sigue pendiente y sus resultados se publican a medida que se cierran. Este documento fija qué se mide, sobre qué datos y con qué límites, antes de medir. Los resultados de la recuperación están en «Resultados de la recuperación».

## Qué se mide y cuándo

| Bloque | Medida |
|---|---|
| 4 · RAG | Calidad de recuperación frente a las cláusulas esperadas; reindexar tras cambiar una cláusula actualiza su registro sin duplicarlo |
| 5 · Agente de triage | Precisión de enrutado y de abstención; el agente solo afirma lo que sostiene la evidencia |
| 6 · Acceso y roles | Pruebas 401/403 y rol revalidado en la base para las acciones sensibles |
| 7 · LangGraph y trazabilidad | Tasa de escalado y de decisiones corregidas por una persona; pruebas adversarias con su medida |
| 10 · Testing del stack Docker completo | La evaluación, incluidas las pruebas adversarias, se ejecuta de forma automática |

El código de evaluación vive en `evaluation/`, fuera de `services/api/`, y trata al sistema como caja negra por HTTP.

## Datos de evaluación

- **33 reclamaciones etiquetadas:** 24 completas, con destino y cláusulas esperadas, y 9 de abstención esperada (6 por campo ausente, 2 sin cláusula relevante y 1 de tipo no reconocible).
- **Son una prueba de concepto**, no una muestra estadística. Las etiquetas las fija una sola persona y los datos son ficticios. Las métricas son indicativas.
- **Las cifras del caso de negocio** (volumen, horas y reclamaciones mal enrutadas) son supuestos y no entran en ninguna métrica.

## Partición desarrollo/evaluación

Se fija en el Bloque 4, **antes de elegir k y el modelo** y antes de medir. El reparto lo genera `evaluation/particionar.py` y queda en `evaluation/particion.json`; se fijó el 26 oct 2026 en el commit `130b144`.

- **Proporción:** aproximadamente dos tercios para desarrollo y un tercio para evaluación.
- **Estratificado:** el reparto se hace por separado dentro de cada grupo (estrato). El estrato es el destino esperado en las reclamaciones completas y el motivo de abstención en las de abstención.
- **Determinista:** dentro de cada estrato, los casos se ordenan por el SHA-256 de su `claim_id` (en hexadecimal, orden ascendente). Los primeros `(4n + 3) // 6` van a desarrollo, siendo n el tamaño del estrato, y el resto a evaluación. Esa fórmula es dos tercios de n redondeados con enteros.
- **Estratos de un solo caso:** van a desarrollo. Por eso `tipo_no_reconocible` no tiene ningún caso de evaluación.
- **Regresión:** `CLM-0011`, `CLM-0012`, `CLM-0013` y `CLM-0016` quedan fuera del reparto y se usan como pruebas de regresión del filtro por ramo.

Recuentos (29 casos repartidos más 4 de regresión):

| Estrato | n | Desarrollo | Evaluación |
|---|---|---|---|
| atencion_cliente | 9 | 6 | 3 |
| reclamaciones_formales | 4 | 3 | 1 |
| compliance_revision | 3 | 2 | 1 |
| fraude | 4 | 3 | 1 |
| campo_ausente | 6 | 4 | 2 |
| sin_clausula_relevante | 2 | 1 | 1 |
| tipo_no_reconocible | 1 | 1 | 0 |
| **Total** | **29** | **20** | **9** |

Los parámetros que se eligen con los casos de desarrollo son tres:

- **k:** cuántas cláusulas devuelve la búsqueda por consulta. Si es muy bajo, la cláusula correcta puede quedarse fuera; si es muy alto, entra ruido.
  - **Elegido: 6** (el menor k con el que el recall medio de desarrollo llega a su máximo).
- **Modelo de embeddings:** el modelo que convierte cada texto en un vector numérico para poder compararlos. Cambia qué cláusulas se consideran cercanas a una reclamación.
  - **Sin cambios:** se mantiene `text-embedding-3-small`; la comparación con `text-embedding-3-large` queda pendiente (ver «Trabajo futuro»).
- **Umbrales:** la puntuación de similitud mínima para aceptar un resultado. De ellos depende cuándo la búsqueda se considera «sin evidencia», base de la abstención.
  - **No se fija ninguno** por ahora (ver decisión D5).

Los casos de evaluación se usan solo para informar el resultado y se ejecutan **una sola vez**.

## Cómo se mide la recuperación

La herramienta es `evaluation/medir_recuperacion.py`: caja negra por HTTP contra `/retrieve`, solo con la biblioteca estándar y sin importar nada de `app/`.

- **Consulta:** el texto íntegro de la reclamación, sin transformarlo. Limitación: incluye importes, fechas y números de póliza, que pueden añadir ruido.
- **Recall:** por caso, la fracción de cláusulas esperadas que aparecen entre las k primeras evidencias (las repetidas cuentan una vez). El recall medio es la media simple de los casos medibles (los que tienen esperadas). «Todas recuperadas» cuenta los casos con recall 1. Los casos sin esperadas se consultan pero no se puntúan.
- **Barrido de k:** se pide k = 10 una vez por caso y el recall de cada k se calcula con sus k primeras evidencias. El prefijo se comprobó a mano en un caso (`CLM-0001`, k = 1, 3, 5 y 6).
- **Filtro por ramo:** en todos los grupos se comprueba que ninguna evidencia viene de un ramo no permitido.
- **Regresión:** cada cláusula esperada debe estar entre las k primeras. Un fallo no se corrige ajustando el k ni las etiquetas: se registra y se analiza. La ejecución termina con código 1 y el resultado se guarda igualmente.
- **Evaluación:** se ejecuta una sola vez, con la configuración final y `--k` obligatorio. La herramienta bloquea una segunda ejecución si ya existe el archivo oficial.
- **Salida:** un JSON por ejecución en `evaluation/resultados/` (oficial, versionado) o en `evaluation/resultados/prueba/` (ignorado por git).

## Resultados de la recuperación

Configuración: k = 6, `text-embedding-3-small` (el JSON no guarda el modelo porque `/retrieve` no lo devuelve), búsqueda exacta por distancia coseno en pgvector, 42 cláusulas y sin umbral.

| Grupo | Casos medibles | Recall medio | Casos con todas las esperadas | Filtro |
|---|---|---|---|---|
| Desarrollo | 14 | 0,7500 | 8 de 14 | 0 incumplimientos |
| Regresión | 4 | 0,9167 | 3 de 4 (falla `CLM-0016`) | 0 incumplimientos |
| Evaluación | 6 | 0,6389 | 2 de 6 | 0 incumplimientos |

Con 6 o 14 casos, un caso mueve mucho el recall, así que se leen como «2 de 6 casos» y no solo como porcentaje.

**Barrido de k en desarrollo:**

| k | 1 | 2 | 3 | 4 | 5 | 6 a 10 |
|---|---|---|---|---|---|---|
| Recall medio | 0,1071 | 0,1786 | 0,3929 | 0,6786 | 0,7143 | 0,7500 |
| Todas recuperadas | 1/14 | 2/14 | 5/14 | 7/14 | 8/14 | 8/14 |

**Lectura:**

- El recall se aplana en k = 6. Seis casos de desarrollo no llegan a 1 ni con k = 10: el límite no es el k, sino la calidad de la recuperación.
- Los fallos se concentran en algunas cláusulas: `VRG-POL-FRA-2.1` era esperada en 4 casos (3 de desarrollo y 1 de evaluación) y no se recuperó en ninguno.
- En evaluación, de 11 cláusulas esperadas entran 6; de las 5 que faltan, 2 quedan en la posición 9 y 3 fuera de las 10 primeras.
- La relevancia ordena bien dentro de una consulta, pero no separa un caso sin cláusula de los buenos: en desarrollo la mejor evidencia de `CLM-0031` (0,5567) supera a la de 6 de 14 casos buenos; en evaluación la de `CLM-0032` (0,4752) queda por debajo de todos.

Los archivos están en `evaluation/resultados/` (`desarrollo-20261205T180345Z.json`, `regresion-20261205T181758Z.json`, `evaluacion-20261205T195506Z.json`) y se reproducen con `python evaluation\medir_recuperacion.py --grupo desarrollo`, `--grupo regresion --k 6` y `--barrido <archivo>`. La evaluación no se repite.

## Pruebas adversarias

Usan un conjunto propio, separado de los 33 casos, para no alterar estas métricas. Su formato se define en el Bloque 5, se miden en el Bloque 7 y se automatizan en el Bloque 10.

## Decisiones de alcance de la evaluación

| # | Decisión | Fecha |
|---|---|---|
| D1 | El objeto de la evaluación son las **reclamaciones de clientes**, no los siniestros | 14 oct 2026 |
| D2 | Se adopta la partición desarrollo/evaluación descrita arriba | 14 oct 2026 |
| D3 | El caso de cobertura se aplaza a la ampliación posterior a la Fase 3; los datos actuales no se tocan | 14 oct 2026 |
| D4 | k = 6, elegido con los casos de desarrollo (el menor k que alcanza el recall máximo observado) | 5 dic 2026 |
| D5 | No se implementa umbral de abstención en este bloque: la relevancia no separa los casos sin cláusula de los buenos con los datos actuales | 5 dic 2026 |
| D6 | La evaluación se ejecuta una sola vez, con la configuración final, y la herramienta bloquea una segunda ejecución | 5 dic 2026 |

## Limitaciones

- Una sola persona etiqueta los datos, y una segunda persona revisaría una muestra antes de cualquier uso fuera del portfolio.
- Los datos son ficticios y pequeños, así que no permiten afirmar un rendimiento general.
- No se afirma cumplimiento de ninguna norma: antes habría que verificar cuál aplica.
- El caso de cobertura aún no existe en los datos.
- La evaluación tiene solo 9 casos y varios estratos aportan uno solo, así que un acierto o un fallo mueve mucho la métrica.
- Una sola etiqueta por caso: `CAN-2.1` remite a `DEV-3.2` para los cobros posteriores a la baja.
  Si la recuperación devuelve la otra, es correcta en el fondo pero cuenta como fallo.
- Solo hay un caso `sin_clausula_relevante` en desarrollo y otro en evaluación, y sus puntuaciones se contradicen: no se ha podido fijar un umbral de abstención ni comprobarlo con rigor.
- La evaluación está gastada (se ejecutó una vez). Cualquier mejora posterior necesita un conjunto nuevo de casos de evaluación, o dejar escrito que el actual ya no es independiente.
- El JSON de resultados no guarda el modelo de embeddings.
- La consulta de cada caso es el texto íntegro de la reclamación; no se ha medido el efecto de limpiarla.

## Trabajo futuro

| Pista | Qué | Cuándo |
|---|---|---|
| Leer `VRG-POL-FRA-2.1` | Comprobar si la etiqueta es razonable o la consulta no se le parece | Al cerrar el Bloque 4 (RAG) |
| Comparar `text-embedding-3-large` | Reindexar y repetir desarrollo y regresión | Al cerrar el Bloque 4 |
| Limpiar la consulta | Quitar importes, fechas y números de póliza y medir | Si hace falta tras medir con el agente |
| Búsqueda híbrida o reranker | Valorar si la recuperación lo justifica | Si hace falta tras medir con el agente |
| Abstención | Más casos negativos y una estrategia demostrada. **El Bloque 5 (agente de triage) no se da por terminado sin ella** | Bloque 5 |

Si se añaden contratos en PDF al corpus, se trocean al indexar; si se admiten documentos del cliente como consulta, hay que decidir cómo se construye la consulta y revisar `MAX_QUERY_LENGTH`.
