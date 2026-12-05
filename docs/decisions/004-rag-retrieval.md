# ADR-004: Decisiones de diseño de la recuperación (RAG, parte 1)

- **Estado:** aceptada
- **Fecha:** 2026-10-27
- **Bloque:** 4. RAG (parte 1)
- **Afecta a:** Bloque 4 (esquema, indexación, `/retrieve` y medida),
  Bloque 5 (generación con citas y validador), Bloque 7 (rol de la base de
  datos, ADR-005), Bloque 10 (testing)
- **Relacionada con:** ADR-001 (pgvector), ADR-002 (formato de los datos),
  ADR-003 (núcleo genérico)

## Contexto
El Bloque 4 indexa las 42 cláusulas de `data/clausulas.json`, las recupera por
similitud con un filtro obligatorio por ramo y mide la calidad de esa
recuperación. Solo recupera: la generación con citas y el validador de citas
son del Bloque 5.

Antes de escribir código se cerraron las decisiones que recoge este ADR, para
que el esquema, la API y la evaluación se construyan sobre ellas. Punto de
partida: una cláusula es un fragmento (97 a 443 caracteres), sin troceado; la
búsqueda es exacta y sin índice (42 filas); y las 33 reclamaciones se
repartieron el 26 oct de forma fija (commit `130b144`): 20 de desarrollo, 9 de
evaluación y 4 de regresión. El filtro por ramo es una condición `WHERE`
obligatoria, no una preferencia de orden: `HOG-7.1`/`AUTO-7.1` y
`HOG-7.2`/`AUTO-7.2` tienen textos idénticos, y por tanto vectores idénticos
(lo usa `CLM-0014`, que espera `HOG-7.2`).

## Decisiones

### D1. Modelo de embeddings
- **Decisión:** `text-embedding-3-small`, 1536 dimensiones. La columna será
  `vector(1536)`. Al indexar se registran modelo, dimensiones, hash y fecha,
  de modo que cambiar de modelo es reindexar.
- **Descartadas:** `text-embedding-3-large` (3072 dimensiones, no cabe en un
  índice `vector`, que llega a 2.000; con 42 filas no hace falta índice) y un
  modelo local (instalación pesada y compatibilidad sin verificar).
- **Motivo:** es el modelo que se conoce, el coste es irrelevante (del orden
  de 0,0001 $ por pasada completa, estimación) y los datos son ficticios.
- **Pendiente:** compararlo con `3-large` usando los casos de desarrollo (con
  `dimensions=1536` o en memoria, dentro de `evaluation/`). Si más adelante se
  ingieren PDF, se reevalúa.

### D2. Medida de la recuperación
- **Distancia:** coseno (`<=>`); similitud = 1 − distancia. Con vectores
  normalizados, coseno, L2 y producto escalar ordenan igual; se elige coseno
  porque su valor se lee como similitud, útil para el umbral (D8).
- **Métrica principal:** recall@k. **Secundaria:** porcentaje de casos con
  **todas** las cláusulas esperadas recuperadas. Descartadas como principal:
  acierto@k (acertar una sola no basta cuando 14 casos esperan dos o tres),
  precisión@k (sale baja por diseño) y MRR.
- **Elección de k:** el más pequeño a partir del cual el recall en desarrollo
  deja de mejorar. Se probará de k = 1 a 10 y se concreta al medir. Con 20
  casos de desarrollo, una diferencia de un caso es ruido.
- **Casos de abstención:** quedan fuera de estas métricas (no tienen cláusulas
  esperadas) y se miden con el umbral (D8).
- **Cláusulas esperadas por reclamación (33):** 9 con ninguna (las
  abstenciones), 10 con una, 12 con dos y 2 con tres. `CLM-0016` es de
  regresión, así que entre los casos medidos solo `CLM-0027` exige k ≥ 3 en
  la métrica estricta.
- **Limitación de las etiquetas:** `CAN-2.1` remite a `DEV-3.2` para los
  cobros posteriores a la baja, y las etiquetas usan `DEV-3.2` en `CLM-0002` y
  `CLM-0005` y `CAN-2.1` en `CLM-0023` y `CLM-0027`. Con una sola etiqueta por
  caso, si la recuperación devolviera la otra cláusula sería correcta en el
  fondo pero contaría como fallo. Las etiquetas no se cambian; se anota en
  `docs/evaluation.md`.
- **Casos de evaluación:** se miran después, una sola vez, para informar.
- **Versión de pgvector:** 0.8.6, comprobada el 28 oct con `\dx vector` (la
  imagen `pgvector/pgvector:pg16` es una etiqueta flotante, así que la versión
  puede cambiar al reconstruirla).
  - **Concretado el 5 dic (medida):** el método y los resultados están en
    `docs/evaluation.md`; aquí solo lo que cierra decisiones anteriores.
    - **k:** 6 por defecto (antes 5), el menor con el que el recall medio de
      desarrollo llega a su máximo (0,75) y no mejora hasta 10. `MAX_K` se
      queda en 10: es el tope de seguridad y lo que necesita la medida.
    - **Límite de la consulta:** se mantiene en 2.000 caracteres (unas 7 veces
      la consulta más larga de los casos, 265).
    - **Conexiones:** no se crea un pool. Abrir la conexión cuesta unos 20 ms
      frente a 370-570 ms por petición.
    - **Reintentos del proveedor:** de 2 a 4 (`52f4c5b`) tras un fallo
      intermitente de DNS al llegar a OpenAI, que daba 503 en `/retrieve`.
      En observación: no se ha repetido.
    - **Umbral de abstención:** no se implementa. La relevancia ordena bien
      dentro de una consulta, pero no separa un caso sin cláusula de los
      buenos: `CLM-0031` (0,5567) supera a 6 de 14 casos buenos de
      desarrollo y `CLM-0032` (0,4752) queda por debajo de todos. Las marcas
      `umbral_aplicado`, `abstencion` y `supera_umbral` siguen en `null`. La
      estrategia de abstención se decide en el Bloque 5.
    - **Evaluación:** se ejecutó una sola vez (k = 6) y la herramienta
      bloquea repetirla.

### D3. Esquema y migraciones
- **Decisión:** migraciones SQL numeradas (`NNN-descripcion.sql`) en una
  carpeta propia, una tabla en la base que registra cuáles se aplicaron y un
  ejecutor pequeño con `psycopg` (ya presente) que aplica las pendientes sin
  repetir ninguna. `services/db/init/` conserva solo la activación de la
  extensión.
  - **Concretado el 28 oct:**
    - **Carpeta:** `services/api/migrations/`. Entra en la imagen con el
      `COPY . .` existente, sin cambios en el compose ni en el Dockerfile. Se
      descartaron `services/db/migrations/` con volumen (depende de permisos del
      montaje) y con contexto de build en la raíz (cambia todo el Dockerfile).
    - **Ejecución:** al arrancar la API, mediante `lifespan` de FastAPI. El
      ejecutor es una función independiente que también se puede lanzar con
      `python -m`, de modo que en el Bloque 7 (rol mínimo) solo hay que mover la
      llamada. Si una migración falla, la API no arranca. Se descartaron el
      servicio `migrate` aparte (es lo que D4 aplazó), el comando manual (la
      Fase 0 exige que `docker compose up` deje el esquema listo) y el script de
      entrada (cambia el `CMD` y depende de los finales de línea).
    - **Concurrencia:** bloqueo de sesión (`pg_advisory_lock`) con clave fija.
      Hoy hay una sola instancia, así que es una precaución, no una protección
      necesaria.
    - **Registro:** el ejecutor crea la tabla con `CREATE TABLE IF NOT EXISTS`;
      columnas `version` (clave primaria), `nombre`, `checksum` y `aplicada_en`.
      El checksum se calcula sobre los bytes del archivo tal cual y hace fallar
      el arranque si se edita una migración ya aplicada. Cada migración se
      aplica en una transacción junto con su fila de registro. Es la única tabla
      creada así; el esquema de negocio va siempre en migraciones.
    - **Esquema de `clausulas` (concretado el 28 oct):**
      - **Qué se embebe y se hashea:** la cadena `titulo + "\n" + texto`,
        exactamente la que se envía al modelo. `titulo` y `texto` se guardan
        también tal cual, para mostrarlos y citarlos. Cambiar el separador cambia
        todos los hashes y obliga a reindexar. Se descartó añadir `ramo` o
        `documento` a la cadena: haría distintos los vectores de `HOG-7.1` y
        `AUTO-7.1` (textos y títulos idénticos), que es lo que justifica el
        filtro `WHERE` obligatorio.
      - **Columnas:** `id` (identidad, clave primaria), `source_id`
        (`text UNIQUE NOT NULL`, el `clause_id` completo del JSON), `titulo`,
        `texto`, `metadatos` (`jsonb` con `ramo` y `documento`), `hash_contenido`,
        `embedding vector(1536)` y, por fila, `modelo`, `dimensiones` e
        `indexada_en`.
      - **Bitácora:** la tabla `indexaciones` (hash del corpus, recuento y fecha
        de cada pasada) irá en una migración `002`, cuando exista el indexador. La
        `001` solo crea `clausulas`.
      - **Filtro por ramo:** `metadatos->>'ramo' = ANY(...)`, sin índice (42
        filas).
  - **Concretado el 29-30 oct:**
    - **Conexión y transacciones:** el ejecutor abre su conexión con
      `autocommit=True` y todo lo de cada migración (el `.sql` y su fila de
      registro) va dentro de `conn.transaction()`. Con `autocommit=False`,
      `pg_advisory_lock` deja la conexión en una transacción implícita y
      `transaction()` no confirma nada al salir (comprobado el 30 oct: estado
      `INTRANS` tras salir; con `autocommit=True`, `IDLE`). `_conectar()` acepta
      el parámetro y su valor por defecto no cambia `/health`. Se descartaron dos
      conexiones (más piezas), el bloqueo de transacción (contradice el de
      sesión) y confirmar a mano (psycopg lo prohíbe dentro de `transaction()`).
    - **Archivos `.sql`:** no llevan `BEGIN`, `COMMIT` ni `ROLLBACK`. Comprobado
      el 29 oct: un `COMMIT` dentro del archivo confirma lo anterior y el
      rollback posterior no lo deshace, rompiendo la atomicidad con el registro.
      Nada lo impide automáticamente: una búsqueda ingenua rechazaría el `BEGIN`
      de un bloque `DO $$`. La regla vive en el módulo del ejecutor. Varias
      sentencias por archivo se ejecutan sin parámetros (protocolo simple),
      comprobado el 29 oct; no contradice D4, que habla de consultas con datos.
    - **Esquema:** todas las columnas de `clausulas` son `NOT NULL`: la fila nace
      ya indexada y el indexador calcula el vector antes de insertar. Relajarlo
      exigiría una migración `DROP NOT NULL`. `id` es `GENERATED ALWAYS`,
      `indexada_en` no tiene `DEFAULT` (la escribe el indexador) y
      `hash_contenido` no lleva `CHECK` de longitud.
    - **Bloqueo:** clave `40001` (convención «bloque + número»); se libera al
      cerrar la conexión (comprobado el 29 oct con dos conexiones).
    - **Checksum:** se calcula sobre el contenido con `\r\n` normalizado a `\n`
      (SHA-256), y sustituye a la frase «bytes del archivo tal cual» de
      «Registro»; CRLF y LF dan el mismo checksum (comprobado el 30 oct).
    - **Nombres y módulo:** tabla de registro `migrations` (`version` `text`,
      p. ej. `'001'`; infraestructura técnica en inglés, dominio en español),
      excepción `ErrorMigracion` y módulo `app/core/migrations.py`.
  - **Concretado el 12 nov:**
    - **Contenido repetido:** regla del cargador de `data/clausulas.json`
      (`b7ebe81`), a la que remite D5. Dos cláusulas con el mismo `titulo` y el
      mismo `texto` se rechazan, salvo que sean de dos ramos específicos
      distintos (`hogar` y `auto`): los pares `HOG-7.1`/`AUTO-7.1` y
      `HOG-7.2`/`AUTO-7.2` se aceptan, porque esa igualdad es lo que justifica
      el filtro `WHERE` obligatorio. Con `comun`, o dentro del mismo ramo, se
      rechaza. Regla deducida de D2 y de este apartado; hasta hoy solo constaba
      en el código y en el CHANGELOG.
  - **Concretado el 13-15 nov:**
    - **Bitácora (`002-indexaciones.sql`, `db7ccd0`):** concreta la frase
      «irá en una migración `002`» de «Esquema de `clausulas`». Una fila por
      cada pasada del indexador que termina, también si no embebe nada; una
      pasada que falla no deja fila. Columnas: `id` (identidad, clave
      primaria), `hash_corpus`, `recuento_corpus`, `modelo`, `dimensiones`,
      `embebidas`, `eliminadas` e `indexada_en`, todas `NOT NULL` y sin
      `DEFAULT` (como en `clausulas`, la escribe el indexador). `modelo` y
      `dimensiones` (D1), `embebidas` y `eliminadas` amplían lo que se
      anunciaba (hash, recuento y fecha).
    - **Hashes:** `hash_contenido` es el SHA-256 (hexadecimal) de la cadena
      indexable codificada en UTF-8. `hash_corpus` es el SHA-256 de las líneas
      `source_id`, tabulador y `hash_contenido`, ordenadas y unidas por `\n`.
      Solo dependen de los datos: el 13 nov el `hash_corpus` calculado en el
      equipo (Windows) y en el contenedor (Linux) empezó igual
      (`48655ab9e6cc`), y el 15 nov volvió al mismo valor tras editar, retirar
      y restaurar el corpus.
    - **Idempotencia:** se embeben las cláusulas que no están en la base y las
      que cambian de hash, de modelo o de dimensiones (cambiar de modelo es
      reindexar, D1); en las pruebas solo se ejercitó el cambio de contenido.
      Los embeddings se piden antes de abrir la transacción, y todo lo que
      escribe la pasada va en una sola: el upsert por `source_id` (`ON
      CONFLICT ... DO UPDATE`), el borrado de huérfanas y la fila de la
      bitácora. Un fallo del proveedor no escribe nada.
    - **Borrado:** las cláusulas que ya no están en el corpus se borran de
      `clausulas` en esa misma transacción. Como la fila desaparece, el ADR-005
      deberá exigir que los eventos de auditoría sean autocontenidos (que no
      dependan de una fila viva de `clausulas`).
    - **Vector:** se envía como texto `'[x1,x2,...]'` (cada número con `repr`)
      y se convierte con `%s::vector`; `metadatos` va con `%s::jsonb`. pgvector
      acepta la notación con exponente (`1e-05`), comprobado el 13 nov con un
      vector de prueba de 4 dimensiones.
    - **Comprobado:** el 13 nov, 42 filas con vectores de 1536 dimensiones y 40
      hashes distintos (los pares `HOG-7.x`/`AUTO-7.x` comparten contenido); la
      segunda pasada no llamó a OpenAI ni reescribió nada. El 15 nov, con una
      copia temporal del corpus: editar una cláusula embebió 1, retirar una la
      eliminó (bitácora con 41), y tras restaurar quedaron 42 cláusulas con el
      mismo `hash_corpus`.
- **Descartadas:** scripts en `init/` recreando el volumen (cada cambio
  borraría datos, inaceptable cuando haya registro de auditoría),
  `CREATE TABLE IF NOT EXISTS` al arrancar (no sabe modificar ni deja
  historial) y Alembic (exige SQLAlchemy, que el proyecto no usa).
- **Motivo:** la base tiene que poder evolucionar sin recrearse.

### D4. Rol de la base de datos
- **Decisión:** la API mantiene el superusuario durante los Bloques 4 a 6
  («A reforzada»). Coincide con el ADR-001, los datos son ficticios y
  reconstruibles y los puertos solo escuchan en `127.0.0.1`.
- **Controles de este bloque:** todo acceso a la base pasa por `_conectar()`,
  la recuperación vive en una única función y las consultas llevan siempre
  parámetros.
- **Descartada:** crear ya un rol de aplicación mínimo (B). Toca varios
  archivos (`.env`, compose con un servicio de migraciones, `_conectar()`,
  migraciones de rol y permisos, pruebas negativas), añade piezas a un bloque
  que ya es grande y se solapa con el ADR-005. El trabajo no desaparece: se
  hace una vez, en el Bloque 7 en lugar del 4.
- **Riesgo asumido:** con el superusuario, una explotación de la API daría
  control total de la base. El rol mínimo limita el daño; no sustituye a las
  consultas parametrizadas.
- **Disparador de revisión:** antes de crear la tabla de auditoría (Bloque 7,
  ADR-005), donde se introduce el rol mínimo.

### D5. Puertos y adaptadores
- **Decisión:** dos puertos, `EmbeddingProvider` (convierte textos en vectores
  e informa de su modelo y dimensiones) y `EvidenceRetriever` (recibe la
  consulta, un filtro genérico y `k`, y devuelve evidencias con su `source_id`
  y su puntuación). Adaptadores reales: OpenAI y pgvector con coseno. Falsos
  para las pruebas, en `services/api/tests/`: vectores deterministas a partir
  del texto y una lista fija de evidencias. La carga de `data/` es una función
  normal de `seguros/`, no un puerto.
- **Reglas:** un puerto se justifica si oculta un sistema externo y hace falta
  un falso para probar. El filtro es genérico (por ejemplo, «el campo `ramo`
  está en `[comun, hogar]`»); traducir «esta póliza es de hogar» a ese filtro
  vive en `seguros/`, porque `core/` no conoce conceptos de seguros (ADR-003).
- **Descartadas:** sin puertos (las pruebas necesitarían red, clave y base);
  «B ligera», sin clases y con el proveedor pasado como parámetro (respeta
  incluso la lectura estricta del ADR-003, pero el contrato es menos
  explícito y modelo y dimensiones viajan aparte); y un tercer puerto para la
  carga de datos (hoy solo hay una fuente, JSON; se reconsidera con la
  ingesta de PDF).
- **Qué no incluye:** ninguna capa de repositorio, fábrica ni registro de
  proveedores.
- **Límite del falso:** prueba la mecánica (reindexar dos veces sin duplicar,
  que un cambio de texto cambia el hash y actualiza el registro, que el filtro
  por ramo se aplica y que una consulta sin resultados no es un error), no la
  calidad de la recuperación, que solo mide `evaluation/` con el modelo real.
- **Sin cambios en `evaluation/`:** sigue siendo caja negra por HTTP y no
  importa nada de `app/`. Eso no choca con la trazabilidad: lo que `/retrieve`
  devuelve (`source_id`, puntuación, hash, metadatos y umbral aplicado) basta
  para auditar y para medir desde fuera.
- **Estructura prevista:** puertos y adaptadores en `app/core/`; la carga y
  la traducción póliza → filtro en `app/seguros/`. Confirmada el 28 oct al
  crear el primer archivo, `app/core/db.py` (`585948d`, con `_conectar()`).
- **Concretado el 31 oct:** interfaz y adaptador de embeddings. El SDK de
  OpenAI y su versión ya constan en D6 y D7b.
  - **Módulos:** el puerto `EmbeddingProvider` y la excepción
    `ErrorEmbeddings` van en `app/core/embeddings.py`, que no importa ningún
    proveedor; el adaptador de OpenAI va en `app/core/openai_embeddings.py`.
    El indexador, `/retrieve` y los falsos de las pruebas dependen solo del
    puerto, y un proveedor nuevo es un archivo nuevo. Se descartaron un único
    módulo (el puerto importaría el SDK) y un paquete con `base.py` (estructura
    prematura con un solo adaptador). Las tres opciones cumplían el ADR-003,
    que separa dominio de infraestructura y no las distingue.
  - **Tipo de puerto:** clase base abstracta (`ABC`) con `modelo`,
    `dimensiones` y `embed` abstractos. Un adaptador o un falso incompleto
    falla al crearse con `TypeError`, sin herramientas adicionales: no consta
    un verificador de tipos que haga cumplir un `Protocol`. Se descartó el
    `Protocol` (menos acoplamiento, pero sin esa comprobación).
  - **Firma:** `embed(textos)` recibe una lista y devuelve una lista de
    vectores en el mismo orden, en una sola petición por lote. El indexador
    embebe las 42 cláusulas de una vez y una consulta se pasa como lista de
    uno. Así un fallo deja la base como estaba, en lugar de a medias. Se
    descartaron un texto por llamada (42 peticiones y riesgo de fallo parcial)
    y dos métodos (dos caminos que pueden divergir).
  - **Comprobaciones del adaptador:** no se confía en el orden de llegada.
    Exige tantos vectores como textos, índices exactamente 0…n-1, coloca cada
    vector por su `index` y verifica que mide `dimensiones`; rechaza una lista
    vacía o un texto vacío antes de llamar. Comprobado el 31 oct: el SDK 3.42.0
    devuelve `index` por elemento y no reordena, y con la clave real dos listas
    con los mismos textos en orden inverso dan vectores cruzados con similitud
    1,0. Límites de la API según el SDK: 2.048 textos por petición (lectura del
    docstring), 8.192 tokens por texto y 300.000 por petición; no afectan a 42
    cláusulas, pero la ingesta de PDF podría exigir trocear en lotes.
  - **Modelo y dimensiones:** atributos fijos del proveedor, los que se piden,
    y el indexador los registra por fila (D1). No se toma como fuente el
    `model` de la respuesta (el 31 oct repitió el nombre exacto, una sola
    observación); la comprobación de dimensiones por vector cubre un desajuste
    entre lo pedido y lo recibido. Se descartó devolverlos con cada respuesta
    (complica el retorno).
  - **Clave:** el adaptador lee `LLM_API_KEY` del entorno al crearse, como
    `db.py`, y falla con `ErrorEmbeddings` si falta o está vacía; se pasa de
    forma explícita al cliente. Se descartó recibirla en el constructor (la
    clave viajaría por más código). El `:?` del compose no protege fuera de
    Docker.
  - **Errores:** `ErrorEmbeddings`, definida en el puerto, cubre las
    validaciones y los errores del SDK (`OpenAIError`), envueltos con un
    mensaje propio y la causa original encadenada. Quien llama captura un solo
    tipo sin importar `openai`. Se descartaron dejar pasar las excepciones del
    SDK (los llamadores conocerían al proveedor) y no tener excepción propia
    (se confundiría con otros errores). Precedente: `ErrorMigracion` (D3).
  - **Tiempo de espera y reintentos:** constantes explícitas en el adaptador,
    30 s y 2 reintentos, en lugar de los valores del SDK (600 s y 2
    reintentos, que dejan una llamada colgada hasta unos 30 minutos). Son
    valores de partida, sin medición, y se ajustarán al medir con el servicio
    real. Se descartaron las variables de entorno (no quedan versionadas, el
    mismo criterio de D8b). Sin comprobar aún: fallos reales de red o de clave
    y el efecto del tiempo de espera; esos caminos solo se probaron con un
    cliente simulado fuera del repositorio.
- **Concretado el 4 nov:** carga de `data/clausulas.json` (`b7ebe81`), una
  función normal de `seguros/`, como fija la decisión.
  - **Módulo y nombres:** `app/seguros/clausulas.py` con la dataclass
    `Clausula`, `cargar_clausulas(directorio)` y la excepción
    `ErrorClausulas`. Quien llama captura un solo tipo, también si falla la
    lectura o el JSON (causa original encadenada). Precedente:
    `ErrorEmbeddings` y `ErrorMigracion`. `core/` no la importa (ADR-003).
  - **`Clausula`:** dataclass inmutable (`frozen=True`) que valida sus cinco
    campos al construirse. Lo que se valida es lo mismo que luego se hashea y
    se indexa, y no debe poder cambiar entre una cosa y la otra.
  - **Reglas:** el archivo es una lista con al menos un elemento; cada
    elemento tiene exactamente los cinco campos, todos texto y no en blanco;
    `clause_id` empieza por `VRG-`; `ramo` es `hogar`, `auto` o `comun`;
    `clause_id` no se repite; y el contenido repetido sigue la regla de D3.
    Del identificador solo se exige el prefijo, no el patrón completo: validarlo
    entero sería frágil si el formato cambia.
  - **Errores:** si alguna regla falla no se devuelve nada y el mensaje lista los
    problemas: uno por elemento inválido, más los de las reglas entre elementos.
    Un elemento inválido queda fuera de las reglas entre objetos, así que sus
    problemas aparecen al corregir el anterior. Una lista vacía es un error:
    un corpus vacío haría que el sistema se abstuviera siempre sin avisar.
  - **`DATA_DIR`:** el cargador recibe la carpeta como parámetro obligatorio y
    no lee el entorno; quien lo llama lee `os.environ["DATA_DIR"]` sin valor
    por defecto, como `db.py` con sus variables. Así las pruebas usan carpetas
    temporales sin tocar el entorno. Se descartaron que la función lea el
    entorno y un valor por defecto, que puede cargar en silencio un archivo
    distinto del desplegado, contra la razón de D7b (lo medido tiene que ser
    lo desplegado). Qué pieza lo lee se decide con el indexador.
  - **Identificador:** `Clausula` conserva `clause_id`, el nombre del JSON, y
    la traducción a `source_id` (el `clause_id` completo, D3) se hace al
    cruzar hacia el núcleo, donde se documentará. Como con las etiquetas, los
    JSON no se renombran y `core/` no conoce nombres del dominio (ADR-003). Se
    descartaron usar `source_id` en la clase (el dominio adoptaría un nombre
    del núcleo y los errores citarían un campo que el archivo no tiene) y
    tener ambos nombres sobre el mismo dato.
  - **Excepción:** solo mensaje de texto, sin atributo con la lista de
    problemas, porque hoy ningún consumidor la necesita; pasar a un atributo
    `problemas` más adelante es sencillo. Se descartaron una excepción
    genérica de carga (`ErrorCarga`, una pieza antes de necesitarla) y
    `ValueError` (se confundiría con otros errores, como en D5 para
    embeddings).
  - **Límite:** el cargador no comprueba el número de cláusulas (42), un dato
    del corpus que cambiaría con la ingesta de PDF. Se cubrirá fuera de él: la
    bitácora `indexaciones` (D3) registrará el recuento y el hash del corpus en
    cada pasada, y una prueba con los datos reales comprobará que toda cláusula
    esperada por una reclamación existe en el corpus. Detectan el cambio, no lo
    impiden. Si el indexador debe detenerse ante un corpus distinto del anterior
    se decide en el Paso 14.
  - **Comprobado el 4 nov:** con los datos reales dentro del contenedor carga
    sin errores, y una copia corrompida se rechaza con 4 problemas agregados.
    Son comprobaciones manuales, sin pruebas automáticas todavía.
- **Concretado el 13-15 nov:** indexador (`db7ccd0`, `32b2dea`, `148eb33`).
  Resuelve «Qué pieza lo lee se decide con el indexador» y «se decide en el
  Paso 14» (nota del 4 nov) y «Sin comprobar aún» (nota del 31 oct).
  - **Módulo:** `app/seguros/indexador.py`, con funciones puras para los
    hashes y el plan (qué embeber y qué borrar), `indexar(...)`,
    `indexar_corpus(...)`, el comando y la excepción `ErrorIndexacion`
    (precedente: `ErrorEmbeddings` y `ErrorClausulas`). Depende del puerto
    `EmbeddingProvider`, no de OpenAI. Los imports de `_conectar`,
    `OpenAIEmbeddings` y `aplicar_migraciones` van dentro de las funciones, para
    que importar el módulo no los exija.
  - **Quién lee `DATA_DIR`:** `indexar_corpus`, con `os.environ.get` y sin valor
    por defecto; si falta lanza `ErrorIndexacion` (en vez de un `KeyError`, para
    que el log del arranque diga qué falta).
  - **Cuándo se ejecuta:** en cada arranque de la API, tras
    `aplicar_migraciones()`, en el `lifespan` y sin permitir borrados (si falla,
    la API no arranca); y como comando
    `python -m app.seguros.indexador [--permitir-borrados]`, que aplica antes
    las migraciones pendientes.
  - **Corpus distinto del anterior:** el indexador tiene una barrera. Si el
    corpus ya no contiene cláusulas que están en la base, se detiene con
    `ErrorIndexacion` (cuenta y primeros identificadores) salvo con
    `--permitir-borrados`; se detiene antes de pedir embeddings y sin escribir
    nada. Un arranque de la API detenido por la barrera se resuelve con el
    comando. Si solo cambia el contenido no se detiene: avisa con un `WARNING`
    cuando el `hash_corpus` difiere del de la última fila de `indexaciones`.
  - **Logs:** `logging.basicConfig(level=logging.INFO)` en el arranque de la API
    y en el comando. Cada pasada registra una línea con el recuento y las
    cláusulas embebidas y eliminadas. El logger del SDK (`httpx2` en la versión
    3.42.0) solo escribe la URL y el estado de la petición, nada sensible.
  - **Fallos del proveedor, comprobados el 15 nov con el servicio real:** clave
    inválida (401, sin reintento), red rechazada (2 reintentos y
    `APIConnectionError`) y un servidor que acepta y no responde
    (`APITimeoutError` a los 93 s: 3 intentos de 30 s). En los tres casos sale
    `ErrorEmbeddings`, con código de salida 1 y sin escribir nada. Los 30 s y los
    2 reintentos se mantienen. `ErrorEmbeddings` lleva solo el nombre del error
    original, pero la traza encadenada del SDK conserva su mensaje, que en un
    401 incluye la clave enmascarada: se revisa antes de compartirla.
  - **Comprobado el 15 nov (barrera):** sin permiso, `ErrorIndexacion`, código 1,
    sin llamada a OpenAI y con la base intacta; con `--permitir-borrados`, se
    borra la cláusula y se anota en la bitácora.
- **Concretado el 16 nov:** logs y errores del comando (`f903239`). Sustituye
  lo que decía la viñeta «Logs» de la nota del 13-15 nov: ya no hay un
  `basicConfig` en cada punto de entrada.
  - **Formato:** `configurar_logs()` (`app/core/logs.py`) fija una sola vez el
    formato `hora nivel logger: mensaje`, con la hora en UTC y la `Z`
    (`2026-11-16T19:04:01Z`). La llaman `main.py`, el comando de migraciones y
    el del indexador. Uvicorn conserva su formato propio, y los colores en los
    logs quedan descartados por ahora.
  - **Errores del comando:** `python -m app.seguros.indexador` atrapa los
    cuatro errores propios (`ErrorMigracion`, `ErrorClausulas`,
    `ErrorIndexacion` y `ErrorEmbeddings`), escribe una línea `ERROR` con su
    mensaje y sale con código 1. Con `--depurar` vuelve a lanzar el error y
    se ve la traza completa, con la causa original encadenada. Cualquier otro
    error no se captura y sale con traza. En la API no cambia nada: si el
    arranque falla, no arranca y sale la traza.
    Límite conocido: `ErrorEmbeddings` lleva solo el nombre del error original
    (ver la nota del 13-15 nov), así que sin `--depurar` su línea es escueta;
    el mensaje del proveedor está en la traza.
  - **Comprobado el 16 nov:** logs con hora UTC y sin líneas duplicadas en el
    arranque de la API y en el comando; con `DATA_DIR` inexistente, una línea
    `ERROR` y código 1, y con `--depurar` la traza completa. Sin ejercitar
    todavía `ErrorIndexacion`, `ErrorEmbeddings` y `ErrorMigracion` en esta
    rama (comparten el `except`); las cubrirá `pytest` en el Paso 17.
  - **Sin bloqueo de sesión:** el indexador no toma
    ningún bloqueo, a diferencia del ejecutor de migraciones (D3). Pide los
    embeddings antes de la transacción y usa `autocommit=True` con
    `conn.transaction()` solo para las escrituras. Se cerró sin tabla de
    opciones, así que no consta el motivo; si hubiera varias instancias a la
    vez, habría que revisarlo.
  - **Requisito para el ADR-005 (completa «Borrado» de la nota del 13-15
    nov):** cada evento de auditoría debería guardar una copia propia de lo
    que usó: `source_id`, `hash_contenido` y el texto de la cláusula en ese
    momento, además del identificador de la pasada de `indexaciones` y su
    `hash_corpus`. Así la auditoría no depende de que `clausulas` conserve
    nada.
- **Concretado el 21-24 nov:** recuperador y `/retrieve` (`770e117`,
  `7f6d78a`, `eb0cd3f`, `6661c06`, `02a1daa`, `3a4184e`, `0492f8d`). Cumple la
  «Estructura prevista» y la completa con una tercera capa.
  - **Contrato (`core/retrieval.py`):** `EvidenceRetriever` recibe la consulta,
    un `MetadataFilter` (campo y valores permitidos) y `k`, y devuelve
    `Evidence`. La evidencia lleva, además de `source_id`, puntuación, hash y
    metadatos, el `titulo` y el `texto`, para que quien cite no tenga que
    volver a la base. La puntuación sigue siendo de la recuperación y no de la
    cláusula (aclaración sobre el ADR-003). Errores: `RetrievalError`, un solo
    tipo para quien llama, con la causa encadenada (precedente:
    `ErrorEmbeddings`).
  - **Adaptador (`core/pgvector_retriever.py`):** `PgvectorRetriever` recibe el
    proveedor de embeddings y una función de conexión (por defecto
    `_conectar`, D4). Una sola consulta, siempre con parámetros
    (`%s::vector`, `%s::text`, `%s::text[]`): `metadatos ->> campo = ANY(...)`
    (concreta el «Filtro por ramo» de D3), orden por distancia coseno y, para
    desempatar, por `source_id`, y relevancia = 1 − distancia (D2). Valida la
    consulta, `k` y el tipo del filtro **antes** de pedir el embedding. Antes de
    buscar comprueba que todo lo guardado en `clausulas` se indexó con el
    modelo y las dimensiones del proveedor; si no, lanza `RetrievalError`
    («hay que reindexar»), porque comparar vectores de modelos distintos
    devolvería resultados sin sentido sin ningún error (cumple «cambiar de
    modelo es reindexar», D1). Abre una conexión por llamada, sin pool; el pool
    se decide en el Paso 16.
  - **Traducción póliza → filtro (`seguros/filtros.py`):** `filtro_por_ramo`
    convierte el ramo de la póliza en el filtro `ramo ∈ {ramo, comun}`, que
    mantiene las cláusulas comunes en toda búsqueda (D3: el filtro es
    obligatorio). Solo acepta un ramo de póliza (`hogar` o `auto`), con
    coincidencia exacta: `"Hogar"` (mayúscula inicial) y `" hogar"` (con un
    espacio delante) se rechazan con `RamoError` (subclase de `ValueError`,
    para poder distinguirla de otros errores de valor). Se prefiere rechazar
    a corregir en silencio, para que lo que se pidió y lo que se buscó sean lo
    mismo.
  - **Tercera capa (`app/api/`):** `app/api/retrieve.py` importa de `core/` y de
    `seguros/`; `core/` sigue sin importar `seguros/` (ADR-003). Ruta:
    `services/api/app/api/`. Se descartaron `app/routes/` (el ADR-003 ya habla
    de la capa `api/`) y poner el endpoint en `main.py` (mezclaría arranque y
    rutas).
  - **`POST /retrieve`:** el cuerpo lleva `consulta`, `ramo` y `k`. La consulta
    se valida (texto no vacío ni en blanco, máximo 2.000 caracteres) sin
    recortarla: lo que llega es lo que se busca y lo que se devuelve. `k` es un
    entero estricto (rechaza `"5"`, `5.0` y `true`), con 5 por defecto y entre
    1 y 10. Los campos desconocidos se rechazan (`extra="forbid"`): un `"K"` en
    vez de `"k"` da 422 en lugar de usar el valor por defecto sin avisar. La
    respuesta devuelve la consulta tal cual, el filtro aplicado, `k` y las
    evidencias, con `relevancia`, `hash_contenido`, `metadatos`, `titulo` y
    `texto` por cada una. El JSON usa el vocabulario del dominio en español,
    salvo `source_id` (D5, nota del 4 nov).
  - **Valores provisionales:** 5 por defecto, 10 como máximo y 2.000 caracteres
    se fijaron sin medir; el máximo de `k` coincide con el rango de prueba de
    D2. Se revisan en el Paso 16.
    - Resuelto el 5 dic: ver D2, «Concretado el 5 dic».
  - **Recuperador perezoso:** se crea al primer uso (`lru_cache`), no al
    importar el módulo, para que importarlo no exija clave ni base. Un fallo no
    queda cacheado: la petición siguiente vuelve a intentarlo. El endpoint es
    `def`, no `async def`, porque el recuperador bloquea (red y base) y FastAPI
    ejecuta las `def` en un hilo aparte.
  - **Errores y trazabilidad:** si falla el recuperador o el proveedor, `503`
    con el nombre del tipo de excepción como único detalle; el mensaje y la
    traza van al log del servidor. El log de cada petición lleva el ramo, `k`,
    la **longitud** de la consulta y el número de evidencias, nunca su texto.
    Las peticiones rechazadas por validación (422) no se registran como
    eventos propios; si deben quedar para auditoría se decide en el ADR-005.
  - **Orden de comprobaciones:** FastAPI resuelve la dependencia del
    recuperador **antes** de validar el cuerpo. Con `LLM_API_KEY` ausente y un
    cuerpo inválido, la respuesta es 503 y no 422. Se acepta y queda anotado.
  - **Completa las «Comprobaciones del adaptador» de la nota del 31 oct:**
    `embed` rechaza también los elementos que no son texto y los que solo
    tienen espacios, y el contrato del puerto lo dice (`02a1daa`).
  - **Seguridad:** `/retrieve` no tiene autenticación ni límite de frecuencia y
    cada petición cuesta una llamada de embeddings. Es asumible porque el
    puerto 8000 solo se publica en `127.0.0.1` (D4). Hay que resolverlo antes
    de exponerlo fuera de localhost.
  - **Convención de nombres (21 nov):** los identificadores nuevos del núcleo
    van en inglés; comentarios, documentación y mensajes de error en español;
    `seguros/` y el JSON de `/retrieve` usan el vocabulario del dominio en
    español. El núcleo antiguo se renombra en el Paso 17.
  - **Comprobado el 24 nov:** con casos de `TestClient` (recuperador falso) y
    contra la API real. Son comprobaciones manuales, sin pruebas automáticas
    todavía; las sustituye `pytest` en el Paso 17. Relevancias observadas (no
    es calibración): unos 0,74 la mejor para una consulta de hogar y unos
    0,38 para una de auto.

### D6. LangChain
- **Decisión:** el Bloque 4 no usa LangChain: `psycopg` y el SDK de OpenAI
  directos, detrás de los puertos de D5. Se revisa al llegar la ingesta de
  PDF, donde `langchain-text-splitters` o sus cargadores podrían usarse como
  herramienta aislada, sin tocar los puertos de recuperación.
- **Motivo:** con 42 filas no aporta nada que justifique las dependencias, se
  solaparía con los puertos propios y oculta pasos que se quieren entender y
  auditar. `PGVectorStore` permite personalizar columnas, así que el choque
  de esquemas no es seguro, pero tampoco hace falta.
- **Nota para la Fase 2:** LangGraph funciona sin el paquete `langchain`, pero
  arrastra `langchain-core` como dependencia.

### D7. Versión de Python
- **Decisión:** Python 3.13 en el contenedor (`python:3.13-slim`, etiqueta
  flotante: recibe los parches de seguridad) y en el entorno local. La misma
  versión menor; el parche puede diferir (el 27 oct: 3.13.18 en el contenedor
  y 3.13.17 en el equipo).
- **Antecedentes:** el contenedor usaba 3.12 y el equipo 3.14.3, y
  `docs/usage.md` lo daba por válido («basta con una versión reciente»,
  commit `b5c8b84`). Era una diferencia conocida y documentada, pendiente de
  decidir si se igualaba. Se decide igualar porque las pruebas con falsos
  importan código de `app/`. El 27 oct las librerías comunes tenían las mismas
  versiones en ambos entornos; la diferencia era solo el intérprete.
- **Descartada 3.12:** python.org no ofrece instalador de Windows más allá de
  la 3.12.10 (versión solo de seguridad y solo código fuente). La 3.13 tiene
  instalador oficial (3.13.17), soporte de seguridad hasta ~octubre de 2029 y
  está dentro del rango documentado de LangGraph (3.10 a 3.13).
- **Corregido en:** `30b7f81` (Dockerfile y dependencias) y `3b0249b`
  (`docs/usage.md` y regla en `docs/architecture.md`).

### D7b. Dependencias
- **Decisión:** las dependencias directas se fijan con versión exacta (`==`)
  en `services/api/requirements.txt` (antes eran rangos): `fastapi==0.143.3`,
  `uvicorn[standard]==0.54.0`, `psycopg[binary]==3.3.6`.
- **Motivo:** la trazabilidad exige que lo medido sea lo desplegado y que un
  build no cambie solo. Se descartó `~=` por la misma razón.
- **Límite:** las dependencias indirectas no se fijan. Ya se observó: entre
  dos construcciones del mismo día, `starlette` pasó de 1.8.0 a 1.10.0. Fijar
  exacto también retrasa los parches de seguridad hasta que se actualice a
  mano. Revisión en el Bloque 7 con un archivo de bloqueo multiplataforma con
  hashes.
- **Concretado el 31 oct:** se añade `openai==3.42.0` a las dependencias
  directas, para el adaptador de embeddings (D6: SDK de OpenAI directo,
  detrás de los puertos de D5). Es la última versión publicada en PyPI el
  31 oct y requiere Python 3.10 o superior. Sus dependencias (`httpx2`,
  `anyio`, `jiter`, `pydantic`, `sniffio`, `typing-extensions`) son
  indirectas y no se fijan, según el límite de este apartado.

### D8. Abstención y umbral
- **Alcance:** en el Bloque 4, abstenerse solo significa «no hay evidencia
  relevante» (`sin_clausula_relevante`). `campo_ausente` y
  `tipo_no_reconocible` no dependen de la similitud y son del triaje
  (Bloque 5).
- **D8a. Resultado:** `/retrieve` devuelve siempre las k mejores con su
  puntuación y una marca `supera_umbral` por evidencia, más `umbral_aplicado`
  y `abstencion` (verdadera si ninguna lo supera). La abstención es un
  resultado normal, no un error. El umbral empieza sin aplicarse y se fija
  tras medir en desarrollo.
  - **Concretado el 24 nov:** `/retrieve` ya incluye `umbral_aplicado`,
  `abstencion` y `supera_umbral` en la respuesta, con valor nulo mientras el
  umbral no se aplica. Así el formato no cambia al fijarlo en el Paso 16.
- **D8b. Dónde vive:** como constante en `seguros/`, versionada en Git, que
  declara el modelo con el que se calibró. Descartadas: variable de entorno
  (no queda versionada), tabla en la base (prematuro) y parámetro de la
  petición (cualquier cliente podría rebajarlo).
- **Límite:** solo hay un caso `sin_clausula_relevante` en desarrollo y otro en
  evaluación. Eso permite comprobar que el umbral separa ese caso de los
  positivos, pero no calibrarlo con rigor estadístico. Los demás casos sin
  cláusulas esperadas se abstienen por otra razón y no sirven de ejemplos
  negativos. Los datos y la partición no se tocan.
- **Nota del 5 dic:** el umbral no se implementa; ver D2,
  «Concretado el 5 dic».

## Aclaraciones a decisiones anteriores
- **ADR-003, «no se crea ninguna abstracción sin segundo caso»:** se entiende
  como regla de las abstracciones **de dominio**, cuyo segundo caso es un
  segundo dominio (Fase 6). Los puertos de infraestructura se justifican por
  ocultar un sistema externo y necesitar un falso para las pruebas; el falso
  cuenta como segundo caso.
- **ADR-003, puntuación de similitud en la evidencia:** la puntuación depende
  de la consulta, así que pertenece a cada recuperación (el resultado de
  `/retrieve`), no a la cláusula almacenada. De la cláusula se guardan texto,
  `source_id`, metadatos y hash de contenido.
- **ADR-001, recuperación aislada en una función:** se cumple con el puerto
  `EvidenceRetriever`.
- **SHA-256:** se usa para integridad y orden (partición, hash de contenido y
  del corpus), no para proteger secretos. Las contraseñas del Bloque 6
  necesitarán una función de derivación lenta y con sal (Argon2id, bcrypt o
  scrypt).

## Consecuencias
- **Positivas:** la recuperación se prueba sin red, clave ni base; el esquema
  evoluciona sin recrearse; la medida y el umbral quedan trazables; el entorno
  de desarrollo coincide con el de ejecución; no se añaden dependencias
  innecesarias.
- **Negativas / riesgos:** dos interfaces y sus adaptadores más; el
  superusuario sigue en uso hasta el Bloque 7; las dependencias indirectas
  flotan; el umbral no se puede calibrar con rigor con un solo caso de
  abstención por similitud; con una única etiqueta por caso, una cláusula
  equivalente cuenta como fallo; la comparación con `3-large` está pendiente;
  `/retrieve` no tiene autenticación ni límite de frecuencia (solo escucha en
  `127.0.0.1`); y `k`, su máximo y el límite de la consulta son provisionales
  hasta medir.
- **Cuándo se revisaría:** D1, si la comparación con `3-large` o la ingesta de
  PDF lo piden; D4, antes de la tabla de auditoría (ADR-005); D5 y D6, con la
  ingesta de PDF; D5 (`/retrieve`), antes de exponerlo fuera de localhost y al
  medir en el Paso 16 (valores provisionales); D7b, en el Bloque 7; D7, cuando
  la 3.13 se acerque al fin de su soporte (~octubre de 2029) o si LangGraph
  (Fase 2) exigiera otra versión; D8, si se amplían los casos de abstención.
