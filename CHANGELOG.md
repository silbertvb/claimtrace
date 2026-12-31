# Changelog
Todos los cambios relevantes de ClaimTrace. Una entrada por día de trabajo.
(La entrada más reciente va arriba.)

## 2026-12-31 · Bloque 4: Paso 17, la medición detiene las respuestas que no puede juzgar

### Añadido
- 43 pruebas nuevas, hasta 800 en la suite, repartidas en los tres commits de código del día. Las de cada arreglo se vieron fallar en el repo antes de su commit.
- Una fila en «Puntos de decisión» de `docs/roadmap.md`: revisar la regla de la respuesta sin evidencias si la búsqueda llega a descartar resultados (`106ddfd`).

### Cambiado
- Cada evidencia debe traer un `source_id` que sea un texto no vacío. Antes un número, un nulo o un texto vacío se aceptaban y bajaban el recall, y una lista terminaba en una traza (`51e84bc`).
- Una respuesta de `/retrieve` sin evidencias detiene la medición. Antes se anotaba recall 0 sin ningún aviso, como si la búsqueda hubiera fallado (`a45fd83`).
- Un filtro aplicado o unos metadatos que no cumplen el formato de la API detienen la medición. Antes, según el valor, terminaban en una traza, se anotaban como incumplimiento o pasaban por otra cosa (`1e42bbc`).
- Con la base y la API reales, y un proveedor de embeddings falso, la medición de desarrollo sigue sin incumplimientos de filtro.

### Decisiones
- D17.52 = A: una respuesta sin evidencias es un error de medida, porque `/retrieve` devuelve siempre las más parecidas (ADR-004).
- D17.53 = A: el filtro aplicado y los metadatos deben cumplir el formato de la API; un dato ausente, nulo o de tipo erróneo detiene la medición.
- D17.54 = A: las medidas rechazadas deberán dejar un registro con su motivo, para que un revisor pueda consultarlo; hoy solo se muestran en la terminal, y se hará en la próxima sesión.
- Límite conocido: la API del proyecto valida su formato y no puede enviar estas respuestas mal formadas; las reglas protegen ante otro servicio o un cambio del formato.

## 2026-12-30 · Bloque 4: Paso 17, el reparto exige cláusulas recuperables y pruebas de la llamada

### Añadido
- 31 pruebas nuevas, hasta 757 en la suite, repartidas en los tres commits de código del día.
- 16 de ellas fijan lo que ya hacían la llamada a `/retrieve` y la comprobación de su respuesta: qué se envía, qué se devuelve y qué se rechaza (`fb9cda9`). Se comprobó en el repo, estropeando el código a propósito, que detectan la falta de una comprobación.

### Cambiado
- `particionar.py` comprueba que cada cláusula esperada existe y es del ramo de la póliza o `comun`, valida las pólizas y exige `policy_id` en cada caso. Antes escribía el reparto con datos que la medición rechaza (`444a8e6`).
- Una URL sin `http://` y un error HTTP cuyo detalle no se puede leer se informan como error de medida. Antes terminaban en una traza (`a2ae067`).
- Con los datos oficiales el reparto no cambia: 20 casos de desarrollo, 9 de evaluación y 4 de regresión.

### Decisiones
- D17.50 = A: cada evidencia deberá traer un `source_id` que sea un texto no vacío; se aplica en el siguiente subpaso.
- D17.51 = A: la posible división de `medir_recuperacion.py` en varios módulos se decidirá cuando estén terminadas sus pruebas, para que ayuden a detectar errores al reorganizarlo.

## 2026-12-23 · Bloque 4: Paso 17, el reparto comprueba los casos como la medición

### Añadido
- 12 pruebas nuevas, hasta 726 en la suite, repartidas en los tres commits de código del día. Las de cada arreglo se vieron fallar en el repo antes de su commit.
- Una fila en «Puntos de decisión» de `docs/roadmap.md`: al crear el reparto de evaluación de un segundo dominio hay que decidir qué comprueba, sin copiar el actual tal cual (`d6f118e`).

### Cambiado
- `particionar.py` comprueba también los casos de regresión. Antes los apartaba mirando solo su `claim_id` y escribía el reparto aunque tuvieran datos erróneos (`964950f`).
- Comprueba que estén `texto` y `clausulas_esperadas` y que su valor valga, con la misma función que la medición; el error nombra el caso y el campo que falta (`9e2e309`).
- Rechaza los casos que se contradicen: cláusulas esperadas con abstención o ninguna sin ella, destino con abstención y motivo sin ella (`3691115`).
- Con los datos oficiales no cambia nada: la prueba que compara el reparto generado con `particion.json` sigue pasando.

### Decisiones
- D17.49 = B: el reparto aplica las mismas reglas de coherencia que la medición, para que «reparto generado» no conviva con casos que la medición rechaza.
- Límite conocido: el reparto todavía no comprueba que las cláusulas esperadas existan y sean del ramo del caso; es el siguiente commit.

## 2026-12-22 · Bloque 4: Paso 17, la medición rechaza casos que se contradicen

### Añadido
- 19 pruebas nuevas, hasta 714 en la suite, repartidas en los tres commits de código del día. Las de cada arreglo se vieron fallar en el repo antes de su commit, salvo las dos que fijan que el campo que no se usa puede faltar, que pasan desde el primer momento.
- Se comprobó en el repo, estropeando el código a propósito y restaurándolo con `git restore`, que esas dos detectan una regla que exigiera el campo sobrante.

### Cambiado
- La medición rechaza un caso con abstención que traiga cláusulas esperadas, y un caso sin abstención que no traiga ninguna (`34e5dac`).
- Rechaza también un caso con abstención y `destino_esperado`, y uno sin abstención con `motivo_abstencion`. Antes hacía caso a un campo e ignoraba el otro sin aviso (`71510c9`).
- Antes de consultar, comprueba que cada cláusula esperada existe en `data/clausulas.json` y es del ramo de la póliza o `comun`. Antes, una cláusula imposible de recuperar bajaba el recall y parecía un fallo de la búsqueda (`bd8cffe`).
- Con los datos oficiales no cambia nada: los 33 casos cumplen las nuevas reglas.

### Decisiones
- D17.45 = A: hay abstención si, y solo si, la lista de cláusulas esperadas está vacía.
- D17.47 = A: con abstención no puede haber destino, y sin ella no puede haber motivo, para que cada caso diga una sola cosa.
- D17.48 = B: la medición comprueba que las cláusulas esperadas se pueden recuperar, porque el generador de datos ya lo hacía pero la medición no lo ejecuta.
- Límite conocido: `particionar.py` no aplica estas tres reglas; no cambia su reparto, pero acepta casos que la medición rechaza.
- Aplazado: si en el futuro el sistema decide coberturas, habrá que revisar la regla de la lista vacía, porque un caso podría abstenerse mostrando las cláusulas en conflicto.

## 2026-12-21 · Bloque 4: Paso 17, el reparto rechaza casos mal formados y repetidos

### Añadido
- 32 pruebas nuevas, hasta 695 en la suite, repartidas en los seis commits de código del día. Las de cada arreglo se vieron fallar en el repo antes de su commit.
- Los grupos de pruebas nuevos llevan un comentario que explica por qué importa lo que comprueban.

### Cambiado
- `particionar.py` usa las mismas reglas que la herramienta de medida. Un `esperado_abstencion` que no es `true` o `false` para el reparto; antes `"false"` contaba como abstención y `0`, `null` o `[]` como no abstención, sin aviso (`d3b385a`).
- Un `destino_esperado` vacío, en blanco o que no es un texto se rechaza en los casos sin abstención. Antes, el vacío escribía un estrato sin nombre y otros tipos rompían sin decir el caso (`5994820`).
- Si falta `esperado_abstencion`, `motivo_abstencion` o `destino_esperado`, el error nombra el caso y el campo en lugar de ser un `KeyError` (`76659cc`).
- Un `claim_id` ausente, vacío o que no es un texto para el reparto e indica la posición del caso; el vacío se escribía antes en el reparto (`9c7c18d`).
- Un elemento de la lista que no es un objeto se rechaza con su posición; con un texto o una lista el mensaje habría culpado a un `claim_id` ausente (`f7a8e70`).
- Un `claim_id` repetido se rechaza nombrándolo, en el reparto y en la medida. La medida admitía un caso de regresión duplicado y el reparto solo lo frenaba con un `assert`, que desaparece con `python -O` (`cfeec61`).
- Con los datos oficiales no cambia nada: la prueba que compara el reparto generado con `particion.json` sigue pasando.

### Decisiones
- D17.46 = A: el reparto reutiliza las reglas de la herramienta de medida en lugar de tener una copia, porque las copias ya se habían separado.
- Los `claim_id` se comprueban con funciones compartidas por el reparto y la medida (presente, texto no vacío y no repetido).
- Convención: un comentario por grupo de pruebas que explique la regla y por qué importa, sin códigos de hallazgos ni de decisiones.
- Aplazado a la siguiente jornada: si la abstención y la lista de cláusulas vacía deben exigirse mutuamente (hoy coinciden en los 33 casos, pero ninguna regla lo obliga).

## 2026-12-19 · Bloque 4: Paso 17, una medición sin casos, argumentos y tipos de los campos de los casos

### Añadido
- 81 pruebas nuevas, hasta 663 en la suite, repartidas en los cinco commits de código del día. Las que acompañan a un arreglo se vieron fallar en el repo antes de corregir el código, salvo los controles que fijan un comportamiento que ya existía y pasan desde el primer momento: una medición válida que sigue escribiendo su archivo, las listas de cláusulas válidas (también con una cláusula repetida) y la lista vacía en un caso de abstención.
- 33 pruebas de `parsear_argumentos` y `comprobar_evaluacion_unica`, que no tenían ninguna (`c9680e5`): cada argumento no válido con su mensaje completo y código de salida 2, los valores válidos con los límites de `--k` (1 y 10) y la regla de una sola evaluación. Esta última usa una carpeta falsa que devuelve los archivos desordenados, porque NTFS ya los ordena y quitar `sorted` no habría roto ninguna prueba con archivos reales.
- Esas 33 pasan desde el primer momento, porque las funciones ya existían. Se comprobó en el repo que detectan fallos estropeando el código a propósito y restaurándolo con `git restore`: sin `is not None` en la condición de `--barrido` y sin `sorted` hacen fallar una prueba cada una, y las dos a la vez, dos. Las otras 31 roturas se probaron solo en una copia de las dos funciones fuera del repositorio; una sobrevive, `--barrido ""`, que depende de cómo el barrido abre su archivo y queda para 17.4.6.
- Una prueba que fija que `K_MAXIMO` vale 10, para que cambiarlo sea una decisión y no un descuido (`c9680e5`).
- Se comprobó en el repo, estropeándolo a propósito, que las pruebas de «falta un campo» que ya había protegen el cambio de `campos_que_faltan` (`df28cbe`): dos fallan sin el `.get` y una con la condición forzada a verdadera.

### Cambiado
- Una medición se detiene con `MedicionError` («el grupo X no tiene casos con poliza que consultar») si su grupo no tiene ningún caso con póliza, antes de escribir nada. Antes terminaba con código 0 y un JSON vacío, y para `evaluacion` ese archivo gastaba la única ejecución permitida; se reprodujo en el repo con datos vacíos y una carpeta temporal (`a939b6d`).
- Una lista de `clausulas_esperadas` que no es una lista de textos no vacíos se rechaza nombrando el caso, antes de ninguna petición; la lista vacía de una abstención sigue siendo válida. Antes, un texto suelto o una lista con números daba un recall de 0,00 sin ningún error, y una lista dentro de la lista fallaba con `TypeError` al calcular el resumen, después de todas las peticiones (`1f46b3e`).
- Un `esperado_abstencion` que no es `true` o `false` se rechaza. Antes, `"false"` y `"no"` contaban como abstención y `null`, `0`, `[]` y `""` como no abstención, sin aviso, y un valor así sin motivo ni destino daba «faltan campos» culpando a otro campo (`df28cbe`).
- Un `texto` que no es un texto con algo más que espacios se rechaza nombrando el caso. Antes, un texto en blanco, un número, una lista o un objeto viajaban a `/retrieve` como consulta (`b6f0d6f`).
- Con los datos oficiales no cambia nada: los 33 casos ya cumplían las tres reglas (`texto` y `clausulas_esperadas` son textos y listas de textos en todos, `esperado_abstencion` es booleano en todos, con 24 casos con cláusulas y 9 abstenciones con la lista vacía) y la evaluación tiene 9 casos.

### Decisiones
- D17.42 = A: una medición cuyo grupo no tiene casos con póliza para con error en los tres grupos, en lugar de aceptar un JSON vacío con código 0.
- D17.43 = A: las pruebas de los argumentos van en un archivo propio, `test_medir_argumentos.py`, como el resto de pruebas de `medir_recuperacion.py`, que están repartidas por tema.
- D17.44 = B: se validan `clausulas_esperadas`, `esperado_abstencion` y `texto`, uno por commit; el `n` de cada estrato no se toca, porque `true` y `1.0` pasan como `1` sin afectar a ninguna medida.
- Principio de diseño para el agente de triaje, que aún no está construido: un resultado vacío no se lee como «todo bien». Una póliza no encontrada, cero cláusulas recuperadas o un ramo entero sin resultados se resuelven con una parada o una abstención, definidas desde la primera versión.
- Aplazados a la siguiente jornada: la misma regla de verdad de `esperado_abstencion` en `particionar.py`, que además no valida `destino_esperado` (falta leer su `main`), y si abstención y lista de cláusulas vacía deben exigirse mutuamente (hoy coinciden en los 33 casos, pero ninguna regla lo obliga).
- Cerrados los tres aplazados de ayer en la herramienta de medida: cero casos en un grupo, los tipos de `esperado_abstencion`, `texto` y `clausulas_esperadas`, y las pruebas de `parsear_argumentos` y `comprobar_evaluacion_unica`.

## 2026-12-18 · Bloque 4: Paso 17, forma y tipos de los datos de la herramienta de medida

### Añadido
- 83 pruebas nuevas, hasta 582 en la suite, repartidas en los ocho commits del día. Las que acompañan a un arreglo se vieron fallar en el repo antes de corregir el código, salvo las que fijan un comportamiento que ya existía (los grupos `5` y `null`, las listas vacías de casos y de pólizas y los datos oficiales), que pasan desde el primer momento.
- Una prueba que fija que una lista de casos vacía, `[]`, es una forma válida de `reclamaciones.json` (`f8ccbf6`). Pasa desde el primer momento; se comprobó que detecta un cambio estropeando el código a propósito (`if not casos:`) y restaurándolo con `git restore`.
- Una prueba que comprueba que las 24 pólizas oficiales (12 de `hogar` y 12 de `auto`) cumplen la regla del ramo, para que la copia de la constante de `evaluation/` no se separe de los datos (`1b39b5c`).

### Cambiado
- Un `reclamaciones.json` que no es una lista, o con un elemento que no es un objeto, se rechaza con `MedicionError` y la posición del caso, en lugar de escapar con un error de Python (`d0dea86`).
- Lo mismo para `polizas.json` (`0d0c2d1`) y para un `particion.json` cuya raíz no es un objeto (`828d356`).
- Un ramo de póliza que no es exactamente `hogar` o `auto` se rechaza antes de medir, con el valor recibido, la lista válida y, cuando la causa es segura, la causa: espacios sobrantes, mayúsculas, o `comun`, que vale para cláusulas pero no para pólizas. Antes la petición llegaba a `/retrieve` y volvía un 422 en plena medición (`1b39b5c`).
- Un `policy_id` de póliza que no es un texto no vacío se rechaza; con una lista o un objeto rompía con `TypeError`, y un número, `null` o un texto vacío se aceptaban sin aviso (`d437234`).
- En los casos, un `claim_id` o un `destino_esperado` que no son un texto no vacío, y un `policy_id` que no es un texto no vacío ni `null`, se rechazan nombrando el campo. Antes, las listas y los objetos rompían con `TypeError` y el resto se rechazaba culpando a otra cosa («no tiene grupo valido», «la poliza no existe», «los estratos no coinciden») (`55abde5`).
- El grupo de un caso en `particion.json` que es una lista o un objeto ya no rompe con `TypeError`: da el mismo mensaje de siempre, «no tiene grupo valido» (`41f8ee4`).
- Con los datos oficiales no cambia nada: la herramienta valida 33 casos, 20 de desarrollo, 9 de evaluación y 4 de regresión, antes y después de los arreglos de los casos y de la partición; la prueba de las pólizas oficiales cubre el del `policy_id`.

### Decisiones
- D17.39 = B: la forma de los tres archivos se comprueba con su raíz y sus elementos, con un commit por origen y sin tocar los tipos de los campos.
- D17.40 = B: el ramo de una póliza se valida contra una constante propia de `evaluation/`, con coincidencia exacta y un `MedicionError` antes de medir; la herramienta no importa nada de `app/` (ADR-004).
- D17.41 = B: se cubren los cinco puntos que rompen con `TypeError` por usar una lista o un objeto como clave, uno por commit de origen; el resto de tipos se aplaza.
- Aplazados a la siguiente jornada: cero casos en un grupo (una ejecución oficial de evaluación sin casos escribiría un archivo vacío y gastaría la única ejecución permitida; es lo que se deduce de leer el código, sin reproducirlo), los tipos de `esperado_abstencion`, `texto` y `clausulas_esperadas`, y las pruebas de `parsear_argumentos` y `comprobar_evaluacion_unica`, que hoy no tienen ninguna.
- Cerrados los dos aplazados de ayer: N17.4-n (ramo mal escrito) y N17.4-o (raíz y elementos de los tres archivos).

## 2026-12-17 · Bloque 4: Paso 17, validación de los datos de la herramienta de medida

### Añadido
- 60 pruebas nuevas, hasta 499 en la suite: 31 de la carga y la validación de casos (`bf6c7ed`) y 29 que acompañan a los arreglos de abajo, cada una vista en rojo antes de corregir el código.
- Las 31 pruebas de carga y validación fijan el comportamiento que ya había; se comprobó que detectan fallos estropeando el código a propósito (JSON inválido, ramo de la póliza, póliza inexistente, abstención, casos de regresión y errores pisados) y restaurándolo con `git restore` tras cada rotura.

### Cambiado
- Un archivo de datos de la herramienta de medida que no está en UTF-8 acaba en `MedicionError`, con la ruta en el mensaje; antes escapaba como `UnicodeDecodeError` (`60101a9`).
- Un `clausulas.json` que no está en UTF-8 acaba en `ErrorClausulas`, nombrando el archivo; era el mismo fallo en la carga del corpus de cláusulas (`312200b`).
- Un caso de evaluación al que le falta un campo se rechaza diciendo qué caso y qué campo, en lugar de romper con `KeyError`, y una abstención con motivo vacío o de solo espacios deja de aceptarse; abstenerse con motivo sigue siendo válido (`002c0a8`).
- `particionar.py` aplica la misma regla y rechaza un motivo de abstención vacío o de solo espacios; el reparto oficial no cambia (`59c07fd`).
- Una póliza sin `policy_id` o sin `ramo`, o con el ramo en `null`, vacío o de solo espacios, se rechaza antes de medir; un ramo `null` se aceptaba sin aviso (`f09d076`).
- Un `particion.json` sin `casos`, sin `estratos` o con un estrato sin `n` se rechaza nombrando la sección o el estrato, en lugar de romper con `KeyError`, `AttributeError` o `TypeError` (`2d65cb8`).
- Dos pólizas con el mismo `policy_id` se rechazan; antes la última pisaba a la anterior y un caso podía medirse con el filtro de otro ramo sin ningún aviso (`7dc007d`).

### Decisiones
- D17.38 = A: la validación comprueba los campos obligatorios de los tres orígenes (casos, pólizas y partición), un commit por origen; se descartó capturar `KeyError` en bloque, que haría pasar un error de programación por un dato inválido.
- Aplazados a la siguiente jornada, con la prueba en rojo y el arreglo pendientes: N17.4-n (un ramo mal escrito pasa la validación) y N17.4-o (una partición que no es un objeto, o un elemento `null` en la lista de casos o de pólizas, seguiría escapando sin convertir).

## 2026-12-16 · Bloque 4: Paso 17, pruebas de la herramienta de medida (reparto y recall)

### Añadido
- 69 pruebas nuevas, hasta 439 en la suite: 27 de `particionar.py` (`fe374dd`) y 42 de las funciones de recall de `medir_recuperacion.py` (`c13cd53`).
- Las pruebas de `particionar.py` escriben solo en carpetas temporales, así que `evaluation/particion.json` no se toca; dos lo leen sin modificarlo: una comprueba que el reparto publicado cumple las reglas (recuentos, casos de regresión apartados, dos tercios por estrato) y otra que se regenera idéntico desde `data/reclamaciones.json`.
- Cada prueba nueva se vio fallar antes de darla por buena: se estropeó el código a propósito (fórmula del reparto, orden por huella, escritura con acentos, aborto si falta un caso de regresión, codificación de la huella, apartado de la regresión, saltos de línea, bordes de `k` y `k_max`) y se restauró con `git restore` tras cada rotura.
- Queda fijado que `todas_recuperadas` con esperadas vacías es un error y no un `True` silencioso, y que el recall mira exactamente las `k` primeras devueltas.

### Decisiones
- D17.37 = A: los fallos de `evaluation/` que hoy escapan sin convertir (URL no válida, JSON con bytes que no son UTF-8, casos con claves ausentes, cuerpo de un error HTTP ilegible, carpeta de salida que no se puede crear, respuesta con una forma inesperada) se corregirán para que acaben en `MedicionError`, uno por grupo y con la prueba en rojo primero. Solo cambian caminos de error y los JSON oficiales no se ven afectados. Hoy no se corrigió ninguno: empiezan en el siguiente subpaso.
- `.vscode/settings.json` (solo `files.eol`) se mantiene versionado; `evaluation/resultados/prueba/` sigue sin versionar a propósito, por `.gitignore`: son ensayos locales, y los tres JSON oficiales del 5 dic sí están en el repositorio.
- Anotados con dueño y disparador en las notas: N17.4-d, N17.4-e, N17.4-f, N17.4-g y N17.4-h (los fallos de `evaluation/` de D17.37, cada uno en el subpaso de su función) y que las dos pruebas del reparto oficial obligan a regenerar a la vez `data/reclamaciones.json` y `evaluation/particion.json` si cambian los datos.

## 2026-12-12 · Bloque 4: Paso 17, pruebas de los adaptadores y errores sin traza ni silencio

### Añadido
- 64 pruebas nuevas, hasta 370 en la suite: 27 de `PgvectorRetriever` con conexión y proveedor falsos (`a086421`), 11 sobre los fallos del proveedor de embeddings (`682d420`), 18 del resto del adaptador de OpenAI (`bc71ac8`), 3 de la configuración de logs (`2c43ba1`), 2 del registro de `/health` (`2a0f31b`), 2 del comando del indexador (`cb6e1a7`) y 1 que exige el filtro por ramo en la consulta de búsqueda (`cf3db81`).

### Cambiado
- Cualquier fallo del proveedor de embeddings, también una respuesta vacía o mal formada, se convierte en `ErrorEmbeddings`; antes podía escapar como otro tipo de excepción (`682d420`).
- `/health` deja en el registro por qué responde 503: el nombre del tipo del error y, si falta una variable de entorno, cuál es; la respuesta no cambia (`2a0f31b`).
- El comando del indexador informa en una línea, sin traza, cuando falta una variable de conexión o falla la base; de un error de `psycopg` solo registra el tipo, y `--depurar` sigue mostrando la traza completa (`cb6e1a7`).

### Decisiones
- D17.32 = C: `embed()` captura cualquier excepción en la llamada al SDK, y `TypeError` y `AttributeError` al procesar la respuesta; se asume que un error de programación en ese bloque se vería como respuesta que no se pudo procesar.
- D17.33 = A: la falta de registro en `/health` se resuelve ahora y no en la limpieza del paso, porque afecta al diagnóstico.
- D17.34 = B: `/health` registra el tipo del error y solo el mensaje propio de configuración; el texto de terceros puede llevar datos de la conexión.
- D17.35 = C: el indexador trata como errores previstos los de configuración y los de base; antes de decidir se reprodujeron los dos con el comando real.
- D17.36 = A: el filtro por ramo se protege con una prueba sobre el texto del SQL, porque la conexión falsa no lo ejecuta; la comprobación contra Postgres queda para la verificación final del paso.
- Anotados con dueño y disparador en las notas: N17.6f (el docstring de `retrieve.py` remite a un archivo que no está en el repositorio) y N17.7h (una frase de ADR-004 sobre excepciones sin ejercitar ha quedado desfasada).

## 2026-12-11 · Bloque 4: Paso 17, arreglos de errores del 422, de configuración, de red y de arranque

### Añadido
- 24 pruebas nuevas, hasta 306 en la suite: 2 del 422 de `/retrieve` (un ramo largo y un ramo corto inválido; `751ea09`), 7 de `db.py` y del recuperador (cada una de las cinco variables que falta, valores que llegan a `psycopg` sin cambios y error de configuración convertido; `d935792`), 1 que fija el 503 con el cuerpo inválido y la clave ausente (`d3cdfea`), 12 de `llamar_retrieve` en `evaluation/tests/test_medir_recuperacion.py` (seis errores de red, cada uno al abrir y al leer la respuesta; `ad4d280`) y 2 del arranque de la API en `test_main_lifespan.py` (un fallo del proveedor que no muestra el texto del SDK y un arranque normal como control; `859c2e7`).
- `ErrorConfiguracion` y `_variable` en `db.py`: el error nombra la variable que falta y nunca su valor (`d935792`).
- `evaluation/tests/` con las primeras pruebas de la herramienta de medida, y `pytest.ini` recoge `evaluation` en `pythonpath` y `testpaths` (`ad4d280`).

### Cambiado
- El 422 de `/retrieve` ya no repite el ramo recibido: un ramo no válido devuelve un mensaje fijo que nombra los ramos válidos, sin el valor ni su tamaño (`751ea09`).
- `_conectar` lanza `ErrorConfiguracion` cuando falta una variable, y el recuperador lo convierte en `RetrievalError` (503 en `/retrieve`). Con una variable ausente la API ni arranca, porque las migraciones del arranque llaman a `_conectar`; el arreglo da un mensaje claro y una defensa propia (`d935792`).
- `llamar_retrieve` (la herramienta de medida) convierte en `MedicionError` cualquier `OSError` y `http.client.HTTPException`, no solo `URLError` y `TimeoutError`: urllib no envuelve en `URLError` los cortes de conexión al leer la respuesta, y uno en mitad de una medición larga habría terminado en una traza en lugar de un mensaje (`ad4d280`).
- El arranque de la API ya no imprime el texto del SDK: si la indexación falla por el proveedor de embeddings, el `lifespan` relanza un `RuntimeError` con el mensaje propio y sin la causa encadenada, que con un 401 lleva la clave enmascarada y uvicorn imprime entera (`859c2e7`).
- La línea larga del 503 de `/health` queda partida en tres, sin cambio de comportamiento (`3341b51`).

### Decisiones
- D17.26 = A: un push al final de cada jornada, en lugar de uno por paso. El Paso 17 creció con los hallazgos y a 10 dic había unos 25 commits solo en el equipo del autor.
- D17.27 = B: `_ramo_valido` lanza un mensaje fijo en lugar del de `RamoError`, que repite el ramo recibido; se descartó añadir un tope de longitud porque, con el mensaje fijo, el tamaño de la respuesta ya no depende de la entrada.
- D17.28 = A: un error propio de configuración con el nombre de la variable, convertido en `RetrievalError` en el recuperador.
- D17.29 = B: `llamar_retrieve` captura `(OSError, http.client.HTTPException)` en lugar de una lista de tipos de red; dentro del `try` solo hay red y decodificación, y la lista explícita dejaba fuera el `OSError` sin subclase propia (red caída durante la lectura), que una prueba demostró.
- D17.30 = C: el `lifespan` corta la cadena de causas del error del proveedor de embeddings en lugar de usar un filtro de enmascarado, que tendría que adivinar el formato de una clave enmascarada; el filtro queda sin implementar, con un disparador: que otro componente empiece a registrar excepciones de terceros.
- D17.31 = C: la línea larga de `/health` se parte en un commit propio, sin mezclarla con el arreglo del arranque.
- Anotados con dueño y disparador en las notas: N17.7e (`.env.example` con `POSTGRES_PASSWORD=change_me`, un marcador), N17.4-a (`llamar_retrieve` construye la petición antes del `try`, así que una URL inválida daría un `ValueError` sin convertir; hoy no hay opción `--url`), N17.4-b (`comprobar_respuesta` no valida cada elemento de `evidencias`) y N17.6e (decidir si `test_main_lifespan.py` se une a `test_main.py`).

## 2026-12-10 · Bloque 4: Paso 17, arreglos del registro del 503, las migraciones y el 422 de `/retrieve`

### Añadido
- 42 pruebas nuevas, hasta 282 en la suite: `test_migrations.py` (20: ejecutor de migraciones con conexión falsa, orden, checksum, reversión, versiones repetidas y registradas sin archivo; `2c203e5`, `8d7d20a`), 3 en `test_retrieve.py` sobre el registro del 503 (`46ccb44`) y 19 sobre el 422 de `/retrieve` (`060cd91`).
- `app/api/validation.py`: manejador de `RequestValidationError` que reduce cada error del 422 a `type`, `loc` y `msg`; se registra en `main.py` y en las fixtures de las pruebas (`060cd91`).

### Cambiado
- `/retrieve` ya no registra la traza del proveedor en el 503: el registro lleva solo el nombre del tipo de la excepción y el de su causa, porque la causa encadenada conserva el mensaje del SDK, que en un 401 incluye la clave enmascarada (`46ccb44`).
- `aplicar_migraciones` falla al arrancar si dos archivos comparten versión (antes de conectar) o si hay versiones registradas sin archivo (tras tomar el bloqueo y antes de aplicar nada); los mensajes listan los nombres o las versiones ordenados (`8d7d20a`).
- El 422 de `/retrieve` ya no devuelve `input` (el valor enviado, sin tope de tamaño, también el de campos no aceptados) ni `ctx` (`060cd91`).

### Decisiones
- D17.23 = A: no registrar la traza (`exc_info`) en el 503, solo nombres de tipo. Un filtro de enmascarado en el registro raíz no cubriría a uvicorn, que usa manejadores propios con `propagate: false` (H17.2b, pendiente).
- D17.24 = B: fallar el arranque ante versiones repetidas o registradas sin archivo; la opción de permitirlas de forma explícita queda aplazada (H17.3c, dueño: el paso de despliegue y retroceso).
- D17.25 = A: lista blanca de claves (`type`, `loc`, `msg`) en un manejador propio, en vez de quitar solo `input`.
- Los hallazgos que corrige este día, con la numeración de las notas: H17.2 (el 503 de `/retrieve` registraba la clave enmascarada), H17.3 (versiones de migración registradas sin archivo, que la API arrancaba sin avisar), H17.3b (dos archivos con la misma versión) y H17.4 (el 422 devolvía el valor enviado).
- Anotados con dueño y disparador en las notas: H17.2b, H17.3c, H17.4b (`msg` del 422 con el valor recibido, por comprobar) y N17.9a (pydantic y starlette sin fijar).

## 2026-12-09 · Bloque 4: Paso 17, arreglo de las etiquetas de filtrado obsoletas y pruebas del indexador

### Añadido
- 76 pruebas nuevas, hasta 240 en la suite: `test_indexador.py` (hashes, etiquetas, huellas, `planificar` y conformidad por clave de etiqueta), `test_indexar.py` (`indexar` con conexión y proveedor falsos), `test_indexar_corpus.py`, `test_indexador_cli.py` y `test_pgvector.py` (`8077171`, `557c4e2`, `a35ee4e`, `e3f567b`, `98d8bf8`, `fe32dda`, `aa51b50`).
- Comprobación con la base real: con el `documento` de una cláusula cambiado, la pasada embebe 1 y actualiza `metadatos`; una segunda pasada embebe 0; al revertir, la base vuelve al estado inicial.

### Cambiado
- El indexador compara también las etiquetas de filtrado (`ramo` y `documento`) con las de la base: un cambio solo de etiquetas ya no deja `metadatos` obsoletos y re-embebe esa cláusula (`764e3a2`). Las etiquetas salen de una función única, `etiquetas`, que usan también la comparación y el `UPSERT` (`76f484d`).
- `hash_corpus` incluye las etiquetas en JSON canónico: cada línea pasa a `source_id<tab>hash_contenido<tab>etiquetas` (`bf07c49`). La línea base del corpus de 42 cláusulas cambia de `48655ab9e6cc…` a `da3ec4790175…`, y el hash calculado en el contenedor (Linux) coincide con el de Windows. La primera pasada tras el cambio avisa una vez de «corpus cambiado» y escribe una fila nueva en `indexaciones` con 0 embebidas.
- `hash_contenido` conserva su contrato: SHA-256 de `titulo + "\n" + texto`, sin etiquetas.

### Decisiones
- D17.20 = C: H17.1 (un cambio solo de etiquetas dejaba `metadatos` obsoletos) se arregla dentro del Paso 17, antes de seguir con las pruebas.
- D17.22 = D: comparar las etiquetas con las de la base; no se cambia el contrato de `hash_contenido` (se descartó meter las etiquetas en la huella del texto).
- D17.22b = B: `hash_corpus` cubre las etiquetas.
- D17.18 = A y D17.19 = A: conexión falsa propia (`FakeConexion`) y parches por la ruta donde viven los nombres.
- Norma estricta: todo hallazgo importante que pueda afectar al comportamiento se resuelve en el momento; si depende de algo aún sin construir, se anotan su dueño y su disparador en el sitio donde se leerá.

## 2026-12-08 · Bloque 4: Paso 17, pruebas de `services/api`

### Añadido
- `.env.*` y `!.env.example` en `.gitignore`: las variantes de `.env` quedan ignoradas y la plantilla `.env.example` sigue versionada (`0142cc5`).
- `services/api/requirements-dev.txt` con `pytest`, `httpx`, `pyflakes` y `pycodestyle` fijados con `==`, y `tests/` y `requirements-dev.txt` excluidos de la imagen en `services/api/.dockerignore` (`1ba53f1`).
- `pytest.ini` en la raíz: las pruebas se ejecutan con `python -m pytest` desde la raíz del repositorio (`1523792`).
- 164 pruebas con falsos en `services/api/tests/`, sin base de datos ni red: filtro por ramo (`1523792`), contratos de `core/` (`aa59afa`), `clausulas.py` con el corpus real incluido (`c1e104f`), y `/retrieve` y `/health` con pruebas de seguridad: el 503 lleva solo el tipo de la excepción y el registro no incluye el texto de la consulta (`dd36659`).

### Decisiones
- Las pruebas se ejecutan en el `.venv` local, desde la raíz y con un único `pytest.ini`. Todo con falsos: la comprobación contra la base real y OpenAI sigue siendo manual hasta la integración continua del Bloque 10.
- Nombres de las pruebas: archivo `test_<módulo>.py`; funciones en español para `seguros/` y en inglés para `core/` y `api/`.
- El 422 de `/retrieve` devuelve en `input` el valor recibido; la prueba no lo fija y queda como límite conocido, con dueño en el Bloque 7.
- La etiqueta «(Step N)» va solo en los mensajes de commit.
- Pendiente del Paso 17: pruebas del indexador y de los adaptadores, pruebas de `evaluation/`, renombrados al inglés, limpieza y documentación de cierre.

## 2026-12-07 · Bloque 4: Paso 17, arranque

### Cambiado
- Copia de trabajo normalizada a LF en 40 archivos de texto, sin cambios de contenido: el repositorio ya guardaba LF.
- `.vscode/settings.json` con `files.eol` en `\n`, para que los archivos nuevos nazcan en LF (`957a19e`).

### Decisiones
- Plan del Paso 17: pruebas con falsos, nombres en inglés, limpieza y herramientas de calidad. Se recogerá en ADR-004 al cerrar el paso.

## 2026-12-05 · Bloque 4: recuperación medida y decisiones de la medida

### Añadido
- Resultados oficiales de la medida en `evaluation/resultados/`: desarrollo, regresión y evaluación, con k = 6 (`b5cb514`, `20ea954`, `e7536c8`).
- `docs/evaluation.md` y README: método, resultados y límites de la recuperación (`4bae1de`).

### Cambiado
- `/retrieve`: `k` por defecto pasa de 5 a 6 y se documentan los límites de la recuperación (máximo 10, consulta de hasta 2.000 caracteres) (`5174707`).
- `docs/architecture.md` y `docs/roadmap.md`: estado actual del Bloque 4 (RAG), con OpenAI en el diagrama, `/retrieve` en la tabla de servicios, la primera entrada de «Deuda de dominio» y la condición de cierre del Bloque 5 (agente de triage) (`0b98f39`).
- ADR-004, D2: nota «Concretado el 5 dic» con k, límite de la consulta, conexiones sin pool, reintentos, umbral no implementado y evaluación de una sola ejecución; punteros desde D5 y D8 (`1f8f594`).

### Verificado
- Recall medio con k = 6: 0,75 en desarrollo (14 casos medibles), 0,92 en regresión (3 de 4; falla `CLM-0016`) y 0,64 en evaluación (6 casos medibles). Sin violaciones del filtro por ramo.
- Son cifras indicativas, no estadísticas: las etiquetas las fija una sola persona.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D2 y D8.
- No se implementa umbral de abstención: la relevancia ordena bien dentro de una consulta, pero no separa un caso sin cláusula de los buenos. La estrategia queda como condición de cierre del Bloque 5.

## 2026-12-04 · Bloque 4: herramienta de medida de la recuperación (cliente, grupos y barrido)

### Añadido
- `evaluation/medir_recuperacion.py`: cliente HTTP de `/retrieve` (`a283e07`); ejecución por grupo (desarrollo, evaluación y regresión) con salida en JSON (`04725a1`); modo `--barrido`, que calcula el recall para cada k a partir de una sola petición con k = 10 (`fda26da`).

### Cambiado
- `OpenAIEmbeddings`: los reintentos suben de 2 a 4 tras un fallo intermitente de DNS al llegar a OpenAI, que daba `503` en `/retrieve` (`52f4c5b`). En observación: no se ha repetido.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5.

## 2026-12-03 · Bloque 4: preparación de la medida de la recuperación

### Añadido
- `evaluation/medir_recuperacion.py`: carga y validación de los datos de la medida (`16cd158`) y funciones puras de recall (`4d810bc`).

### Cambiado
- Avisos de estilo corregidos en `evaluation/particionar.py` (`ff86ffb`).

## 2026-11-25 · Bloque 4: decisiones del Paso 15 en el ADR-004

### Cambiado
- ADR-004, D5: nota «Concretado el 21-24 nov» (contrato y adaptador del recuperador, traducción póliza → filtro, tercera capa `app/api/`, `POST /retrieve`, errores y trazabilidad, seguridad y convención de nombres). D8a: `/retrieve` ya devuelve `umbral_aplicado`, `abstencion` y `supera_umbral` con valor nulo hasta fijar el umbral. Consecuencias: se añaden los riesgos de `/retrieve` sin autenticación ni límite de frecuencia y de los valores provisionales (`3e5b407`).

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5 y D8.

## 2026-11-24 · Bloque 4: recuperador pgvector, filtro por ramo y `POST /retrieve`

### Añadido
- `app/core/pgvector_retriever.py`: `PgvectorRetriever`, el adaptador del puerto `EvidenceRetriever` sobre la tabla `clausulas`. Valida la consulta, `k` y el filtro antes de pedir el embedding, ordena por distancia coseno con desempate por `source_id` y lanza `RetrievalError` si lo indexado no coincide con el modelo y las dimensiones del proveedor o si falla la base (`eb0cd3f`).
- `app/seguros/filtros.py`: `filtro_por_ramo(ramo)`, que convierte el ramo de la póliza (`hogar` o `auto`) en el filtro «ese ramo más `comun`», y `RamoError` (subclase de `ValueError`) para cualquier otro valor, con coincidencia exacta (`6661c06`).
- `app/api/retrieve.py` (capa nueva `app/api/`): `POST /retrieve`, con `consulta`, `ramo` y `k` (5 por defecto, entre 1 y 10, entero estricto). Devuelve la consulta tal cual, el filtro aplicado y las evidencias con `relevancia`, `hash_contenido`, `metadatos`, `titulo` y `texto`. Rechaza campos desconocidos (`extra="forbid"`) y, si falla el recuperador, responde `503` con solo el tipo de la excepción (`3a4184e`, comentario aclarado en `0492f8d`).

### Cambiado
- `OpenAIEmbeddings.embed` rechaza con `ErrorEmbeddings` los textos que no son `str` o están en blanco, y el docstring de `EmbeddingProvider.embed` documenta esas entradas. Se corrige el salto de línea final de `openai_embeddings.py` y `embeddings.py` (`02a1daa`).
- `app/main.py`: registra el router de `/retrieve`, reescribe el docstring y corrige el salto de línea final. `docker-compose.yml`: el comentario del servicio `api` dice «Por ahora expone /health y /retrieve.» (`3a4184e`).

### Verificado
- `pycodestyle`, `pyflakes` y ASCII sin avisos en los archivos nuevos (`pgvector_retriever.py`, `filtros.py`, `retrieve.py`). En los antiguos se compara con HEAD: siguen los `E501` de `openai_embeddings.py` (cinco), `embeddings.py` (uno) y `main.py` (línea 51), anteriores a estos cambios.
- `PgvectorRetriever` contra la base real, con un proveedor falso: 12 casos (la cláusula usada como consulta sale la primera con relevancia 1.0; un campo de filtro malicioso no ejecuta SQL; modelo distinto y base caída lanzan `RetrievalError`).
- `filtro_por_ramo` con el recuperador real: `hogar` devuelve 33 evidencias y `auto` 32, sin ramos cruzados. `embed` contra el código real: 8 casos (7 rechazos y un texto normal que devuelve 1 vector de 1536).
- `POST /retrieve` contra la API real: 8 casos (dos consultas válidas con `k=5`; `ramo` con mayúscula, consulta en blanco, `k` como texto, `k=11`, campo extra y consulta de 2001 caracteres dan `422` con su mensaje). Además, 17 casos de `TestClient` con un recuperador falso, fuera del repositorio.
- Relevancias observadas (no es calibración): unos 0,74 la mejor para una consulta de hogar y unos 0,38 para una de auto.
- Sin probar con `pytest`: todo lo anterior son comprobaciones manuales; las sustituye `pytest` en el Paso 17.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5 (la nota se añade el 25 nov).
- Descartados: `app/routes/` para la capa HTTP (el ADR-003 ya habla de `api/`), crear el recuperador al importar el módulo y devolver el mensaje completo de la excepción en el `503`.
- `/retrieve` no tiene autenticación ni límite de frecuencia y cada petición cuesta una llamada de embeddings; solo es accesible desde `127.0.0.1`. Hay que resolverlo antes de exponerlo.
- `k`, su máximo (10) y el límite de la consulta (2.000 caracteres) son provisionales hasta medir en el Paso 16.

## 2026-11-23 · Bloque 4: contrato del recuperador

### Añadido
- `app/core/retrieval.py`: `RetrievalError`, `MetadataFilter`, `Evidence` y el puerto `EvidenceRetriever` (`retrieve(query, filter, k)`), sin dependencias externas. El resultado va ordenado por relevancia, devolver menos de `k` no es un error y la consulta no se recorta (`7f6d78a`).

### Verificado
- `pycodestyle`, `pyflakes` y ASCII sin avisos. Script de comprobación con las 15 salidas esperadas. API viva (`42 clausulas, 0 embebidas, 0 eliminadas`) y `/health` con `ok`.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5.

## 2026-11-21 · Bloque 4: ayudante de vectores en el núcleo

### Cambiado
- `_vector_texto` pasa de `app/seguros/indexador.py` a `app/core/pgvector.py` como `vector_to_text`, sin cambiar su comportamiento, para que el recuperador y el indexador compartan la misma conversión (`770e117`).

### Verificado
- `pycodestyle` y `pyflakes` sin avisos. Script que compara la función nueva con la antigua en cuatro casos. Arranque de la API con `42 clausulas, 0 embebidas, 0 eliminadas` y `/health` con `ok`.
- Antes del commit se detectó que la llamada del indexador seguía con el nombre antiguo; se corrigió.

### Decisiones
- Convención de nombres: los identificadores nuevos del núcleo van en inglés y el núcleo antiguo se renombra en el Paso 17. Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5.

## 2026-11-16 · Bloque 4: logs compartidos y errores del indexador

### Añadido
- `app/core/logs.py`: `configurar_logs()`, que fija el formato de los logs (hora en UTC, nivel, logger y mensaje, por ejemplo `2026-11-16T19:04:01Z INFO ...`). Lo llaman `main.py`, el comando de migraciones y el del indexador (`f903239`).
- Opción `--depurar` en el comando del indexador: muestra la traza completa del error (`f903239`).

### Cambiado
- El comando del indexador resume en una línea `ERROR`, con código de salida 1, los cuatro errores propios (`ErrorMigracion`, `ErrorClausulas`, `ErrorIndexacion` y `ErrorEmbeddings`). Cualquier otro error sigue saliendo con la traza completa (`f903239`).
- Los tres `logging.basicConfig` (`main.py`, `migrations.py` e `indexador.py`) se sustituyen por `configurar_logs()`. Uvicorn conserva su formato (`f903239`).

### Verificado
- `pycodestyle` sin avisos en `logs.py` e `indexador.py`. `main.py` y `migrations.py` conservan avisos anteriores a este cambio (`E501` y `W292`).
- Arranque de la API: línea del indexador con hora en UTC, sin líneas duplicadas. Comando del indexador: pasada normal con 0 embebidas. Comando de migraciones sin errores.
- Con `DATA_DIR` apuntando a una carpeta inexistente: una sola línea `ERROR` y código 1; con `--depurar`, traza completa con la causa original encadenada y código 1.
- Sin probar: `ErrorIndexacion`, `ErrorEmbeddings` y `ErrorMigracion` en esta rama (comparten el mismo `except` que `ErrorClausulas`); las cubrirá `pytest` en el Paso 17.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5.
- Descartados por ahora: colores en los logs y unificar el formato de Uvicorn.

## 2026-11-15 · Bloque 4: verificación del indexador con el servicio real

### Cambiado
- ADR-004, D3 y D5: notas «Concretado el 13-15 nov». D3: bitácora `indexaciones`, hashes, idempotencia, borrado y vector. D5: módulo, cuándo se ejecuta, barrera de borrados, logs y fallos del proveedor. Resuelven las frases pendientes sobre la migración `002`, quién lee `DATA_DIR`, «se decide en el Paso 14» y «Sin comprobar aún».

### Verificado
- Con una copia temporal del corpus fuera de `data/` (sin commit): corpus idéntico, 0 embebidas y sin llamada a OpenAI; al editar una cláusula, 1 embebida y aviso de corpus cambiado.
- Retirar una cláusula: sin permiso, `ErrorIndexacion`, código 1, sin llamar a OpenAI y sin escribir; con `--permitir-borrados`, 1 eliminada y fila nueva en la bitácora.
- Consulta de distancia `<=>` y filtro por ramo sobre `metadatos`.
- Fallos del proveedor con el servicio real: clave inválida (401, sin reintento), red rechazada (2 reintentos) y servidor que no responde (`APITimeoutError` a los 93 s, 3 intentos de 30 s). En los tres casos `ErrorEmbeddings`, código 1 y nada escrito en la base.
- Restauración con el corpus real: mismo `hash_corpus` que el 13 nov.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3 y D5.

## 2026-11-13 · Bloque 4: indexador idempotente

### Añadido
- `services/api/migrations/002-indexaciones.sql`: tabla `indexaciones`, una fila por pasada del indexador que termina (`db7ccd0`).
- `app/seguros/indexador.py`: hashes de contenido y de corpus, plan de qué embeber y qué borrar, `indexar(...)` y la excepción `ErrorIndexacion` (`32b2dea`); `indexar_corpus(...)` y el comando `python -m app.seguros.indexador [--permitir-borrados]` (`148eb33`).

### Cambiado
- `app/main.py`: el `lifespan` llama a `indexar_corpus()` tras `aplicar_migraciones()`, y se activa `logging.basicConfig(level=logging.INFO)` (`148eb33`).

### Verificado
- `pycodestyle` sin avisos en `indexador.py`, tras corregir dos avisos de espacios en blanco.
- Primera pasada con la base y OpenAI reales: 42 cláusulas embebidas, vectores de 1536 dimensiones, 40 hashes distintos y una fila en la bitácora.
- Segunda pasada y reinicio de la API: 0 embebidas, sin llamada a OpenAI y sin reescribir cláusulas.
- El `hash_corpus` calculado en el equipo (Windows) y en el contenedor (Linux) empieza igual; pgvector acepta la notación con exponente (`1e-05`).
- `/health` responde `ok` tras el arranque con indexación.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3 y D5.
- Las cláusulas que ya no están en el corpus se borran, solo con `--permitir-borrados`; el arranque de la API nunca borra. El ADR-005 deberá exigir eventos de auditoría autocontenidos.
- El vector se envía como texto y se convierte con `%s::vector`.

## 2026-11-12 · Bloque 4: preparación del indexador

### Cambiado
- ADR-004, D3: nota «Concretado el 12 nov» con la regla de contenido repetido del cargador, a la que remite D5.
- Errata del 4 nov en este archivo: la nota «Concretado el 4 nov» estaba solo en D5, no en D3.

### Verificado
- La regla de la nota coincide con `clausulas.py`.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3.

## 2026-11-04 · Bloque 4: cargador de cláusulas

### Añadido
- `app/seguros/clausulas.py`: dataclass `Clausula` (inmutable, valida sus campos al construirse), `cargar_clausulas(directorio)` y excepción `ErrorClausulas`. Si algo falla no devuelve nada y el error lista los problemas (uno por elemento inválido, más los de las reglas entre elementos).
- `Clausula.texto_indexable`: cadena que se embebe y se hashea, `titulo + "\n" + texto` (`b7ebe81`).
- Paquete `app/seguros/` (`b7ebe81`).

### Cambiado
- ADR-004, D5: nota «Concretado el 4 nov» con las decisiones del cargador.
- `docs/architecture.md`, «Idioma de los nombres»: las herramientas de `evaluation/` también llevan nombre en español; sin renombrados.

### Verificado
- `pycodestyle` sin avisos.
- Con los datos reales dentro del contenedor, `clausulas.json` carga sin errores.
- Con una copia corrompida, el cargador la rechaza y agrupa 4 problemas en un solo error.
- Prueba local de `Clausula` con 9 comprobaciones: representación, cadena indexable, igualdad de cadena en el par hogar/auto, inmutabilidad y 5 rechazos (documento en blanco, `clause_id` nulo, prefijo, ramo y texto que no es texto).

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3 y D5.
- Se exige solo el prefijo `VRG-`, no el patrón completo del identificador.
- El contenido idéntico solo se admite entre ramos específicos distintos; con `comun` o con el mismo ramo se rechaza.

## 2026-10-31 · Bloque 4: puerto de embeddings y adaptador de OpenAI

### Añadido
- `app/core/embeddings.py`: puerto `EmbeddingProvider` (clase base abstracta con `modelo`, `dimensiones` y `embed(textos)`) y excepción `ErrorEmbeddings` (`a5abfda`).
- `app/core/openai_embeddings.py`: adaptador de OpenAI. Lee `LLM_API_KEY` del entorno, usa un tiempo de espera de 30 s y 2 reintentos, y valida la respuesta (número de vectores, `index` y dimensiones), colocando cada vector por su `index` (`a5abfda`).
- Dependencia `openai==3.42.0` en `requirements.txt` (`a5abfda`).

### Cambiado
- ADR-004, D7b: nota «Concretado el 31 oct» con la dependencia de `openai` (`cc507d5`).
- ADR-004, D5: nota «Concretado el 31 oct» con las decisiones del puerto y el adaptador de embeddings.

### Verificado
- Con la clave real, el permiso restringido (solo Embeddings) basta: el modelo devuelto es `text-embedding-3-small` y el vector mide 1536 dimensiones.
- Con dos listas con los mismos textos en orden inverso, los vectores salen cruzados con similitud 1.0 (a 4 decimales); dos textos distintos dan 0.3156.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D5, D6 y D7b.

## 2026-10-30 · Bloque 4: acceso a datos y clave de OpenAI

### Añadido
- La API monta `data/` en solo lectura (`./data:/data:ro`) y recibe `DATA_DIR=/data` (`934d3b6`).
- La API recibe `LLM_API_KEY` desde `.env`; el compose exige que esté definida (`2840377`).

### Cambiado
- ADR-004, D3: apartado «Concretado el 29-30 oct» con las decisiones del ejecutor de migraciones (`01afa4b`).
- Comentario de `LLM_API_KEY` en `.env.example` (`2840377`).

### Verificado
- Con `autocommit=False`, tras `pg_advisory_lock` la conexión sigue en transacción (`INTRANS`) al salir de `transaction()`; con `autocommit=True` vuelve a `IDLE`.
- CRLF y LF dan el mismo checksum.
- Con `python -m app.core.migrations`, dos ejecuciones seguidas no repiten nada.
- Una migración ya aplicada y editada lanza `ErrorMigracion`; un nombre inválido falla antes de tocar la base.
- `appuser` lee `/data` y el montaje es de solo lectura.
- `/health` responde `ok` con el montaje de `data/` activo.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3.

## 2026-10-29 · Bloque 4: migración 001 y ejecutor

### Añadido
- `app/core/migrations.py`: ejecutor de migraciones SQL, lanzable con `python -m app.core.migrations` y enganchado al arranque de la API mediante `lifespan`. Aplica las pendientes en orden, cada una en su transacción junto con su fila de registro, con bloqueo de sesión (`pg_advisory_lock`, clave 40001) y checksum SHA-256 con saltos de línea normalizados a LF (`c2ed762`).
- `services/api/migrations/001-clausulas.sql`: tabla `clausulas`, con todas las columnas `NOT NULL` y `embedding vector(1536)`.
- Tabla de registro `migrations`, creada por el ejecutor.

### Cambiado
- `_conectar()` acepta el parámetro `autocommit` (por defecto `False`, así que `/health` no cambia) y `main.py` aplica las migraciones al arrancar.

### Verificado
- Con la base real: el bloqueo se libera al cerrar la conexión; un `.sql` con varias sentencias se ejecuta sin parámetros dentro de una transacción; un `COMMIT` dentro del `.sql` rompe la atomicidad (de ahí la regla de no incluirlo).
- Dos arranques seguidos (el segundo, tras reiniciar la API) no repiten la `001`.
- Esquema real: 10 columnas, `embedding` de tipo `vector(1536)`, `clausulas` vacía hasta que exista el indexador.

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3. La frase del checksum («bytes tal cual») queda desfasada a propósito: el checksum se calcula sobre el contenido normalizado a LF.
- Pendiente para las pruebas con falsos del Bloque 4: varias sentencias por archivo con el ejecutor real.

## 2026-10-28 · Bloque 4: migraciones y esquema

### Añadido
- `app/core/db.py`, con `_conectar()` movida desde `main.py` para que el ejecutor y el recuperador no dependan del punto de entrada (`585948d`).

### Cambiado
- Entradas del 25 al 27 oct que faltaban en este archivo (`cd221e8`).
- ADR-004: migraciones concretadas en D3 (`2c14f61`); esquema de `clausulas`, versión de pgvector (0.8.6) y confirmación de `app/core/` (`43696e8`).

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md), D3 y D5.


## 2026-10-27 · Bloque 4: entorno y decisiones de recuperación

### Añadido
- ADR-004: decisiones de diseño de la recuperación (RAG, parte 1), con índices en `architecture.md` y `decisions/README.md` (`2f2c38e`).
- Limitaciones de las etiquetas y del umbral de abstención en `docs/evaluation.md` (`282bffa`).

### Cambiado
- La imagen de la API pasa a `python:3.13-slim` y las dependencias directas se fijan con versión exacta (`30b7f81`).
- `docs/usage.md` y la regla de Python en `architecture.md` se alinean con la versión del contenedor, 3.13 (`3b0249b`).
- Comentarios explicativos en `evaluation/particionar.py` (`99c7358`).

### Decisiones
- Ver [ADR-004](docs/decisions/004-rag-retrieval.md): D1 a D8 y D7b.

## 2026-10-26 · Bloque 4: partición de las reclamaciones

### Añadido
- Partición estratificada de las 33 reclamaciones: 20 de desarrollo, 9 de evaluación y 4 de regresión (`130b144`).
- Reglas de la partición documentadas en `docs/evaluation.md` (`24d1dfb`).

### Cambiado
- Corregida la ruta de `main.py` en el ADR-003 (`001ad43`).

## 2026-10-25

### Cambiado
- Cifras del caso marcadas como supuestos; definidos los datos de evaluación y la partición (`f4b50ac`).

## 2026-10-24

- Alcance aclarado: reclamaciones de clientes, no siniestros; glosario en `architecture.md` (`fc874fc`).
- Regla «propuesta y ejecución»: el agente solo propone y cerrar exige aprobación registrada (`4a44d41`).
- Regla «seguridad desde el origen del riesgo» (`2c6a0ae`).
- La Fase 3 se cierra al terminar el Bloque 7; las pruebas adversarias se miden allí y se automatizan en el Bloque 10. Roadmap alineado.
- El Bloque 4 incluye una prueba de cambio de versión: modificar una cláusula cambia su hash y reindexar actualiza el registro sin duplicarlo.
- Nombre del Bloque 10 unificado como «Testing del stack Docker completo» en README y Roadmap.

## 2026-10-17 · Bloque 2: entorno de desarrollo local

### Añadido
- Sección "Desarrollo local" en `docs/usage.md` (entorno virtual opcional).
- Problema frecuente en `docs/usage.md`: error de `POSTGRES_PASSWORD` sin definir.
- Comentario de contexto sobre el endpoint `/health` en `services/api/app/main.py`.

### Cambiado
- Los encabezados del changelog usan solo la fecha, sin el número de día.

## 2026-10-12 · Revisión de estructura y licencia

### Añadido
- `.gitattributes`: normaliza los finales de línea a LF para que Windows y WSL vean los mismos cambios.
- `docs/decisions/README.md`: índice de los ADR.

### Cambiado
- `README.md`: sección «Licencia» que indica que es un proyecto de portfolio con todos los derechos reservados y datos ficticios.
- `services/api/main.py` pasa a `services/api/app/main.py` y el Dockerfile arranca `app.main:app`. Sin cambios de comportamiento: `/health` responde igual.

### Decisiones
- Estructura de la API en paquete `app/` con capas bajo demanda; el núcleo no depende de la capa de seguros.
- Los datos de prueba se montarán en la API en solo lectura (`./data:/data:ro`) y la indexación correrá dentro del contenedor; el cambio del compose se hará en el Bloque 4.
- Pruebas del código en `services/api/tests/`, separadas de `evaluation/`.
- Nombres: genérico en inglés; capa de seguros, datos y scripts en español.

## 2026-10-11 · Diagrama del flujo en el Roadmap

### Añadido
- `docs/img/claimtrace-piramide-minto-flujo-e2e.png`: diagrama del flujo de extremo a extremo del MVP (Fases 0 a 3), con un caso ilustrativo ficticio. Es un diseño objetivo y está sujeto a revisión según se cierren los bloques.

### Cambiado
- `docs/roadmap.md`: incluye el diagrama con un pie que indica que es el flujo objetivo y qué está implementado.
- `docs/decisions/001-vector-db.md`: corrección de erratas y del tamaño del corpus («decenas de cláusulas»).

## 2026-10-09 · Roadmap: decisiones y documentación de arquitectura

### Añadido
- `docs/roadmap.md`: versión pública del Roadmap, con fases, bloques, criterio de «hecha» por fase y puntos de decisión.
- ADR-003: núcleo genérico y capa de seguros.
- `docs/architecture.md`: secciones «Reglas de arquitectura» y «Deuda de dominio».
- README: enlaces a la documentación y secciones «Alcance» y «Evaluación».

### Cambiado
- ADR-002: numeración de bloques alineada con el README (Bloque 5 = agente de triage, Bloque 10 = testing del stack completo) y referencia al ADR-003.
- `docs/architecture.md`: estado a 9 oct y `evaluation/` en el diagrama.

### Decisiones
- Enrutado ahora y cobertura como ampliación posterior a la Fase 3.
- Ingesta de PDF como ampliación posterior a la Fase 3, con punto de decisión escrito.
- n8n en la Fase 4; solo transporta, las decisiones y el escalado viven en LangGraph.
- Evaluación repartida por bloques, con código en `evaluation/` fuera de la API; un bloque no se cierra sin su medida.
- Núcleo sin campos de seguros; los nombres de las etiquetas de los JSON se conservan.
- Portfolio ahora; si la Fase 6 sale bien, se decide si continúa más allá.

## 2026-10-08 · Bloque 3: revisión, commit y documentación

### Añadido
- `scripts/generar_datos.py`, `data/polizas.json` (24 pólizas) y `data/usuarios.json` (3 usuarios) en el repositorio.
- ADR-002: formato de los datos de prueba y criterios de etiquetado.

### Cambiado
- Revisión del script: comentarios de las constantes, espaciado y líneas de 120 caracteres como máximo (`pycodestyle` sin avisos). Mismos datos generados que antes (mismos hashes).
- `docs/architecture.md`: estado a 8 oct, mención de `scripts/`, reglas de pólizas canceladas y de `policy_id` nulo, y sección del generador y la validación.

## 2026-10-07 · Bloque 3: comprobaciones del generador de datos

### Añadido
- 12 comprobaciones de coherencia en `scripts/generar_datos.py`: importe de CLM-0004, fechas de alta, `policy_id` existentes, cláusulas existentes, destino y abstención, totales, cláusulas de fraude, pólizas canceladas, ramo de las cláusulas, recibos duplicados, campos requeridos e importe y mes en el texto.
- `validar()`, que junta los errores de todas las comprobaciones, y `main()`, que valida antes de guardar y termina con código 1 si hay errores (sin escribir nada).

### Decisiones
- El mismo día del alta cuenta como cubierto: error solo si la fecha de la reclamación es anterior al alta.
- Cada problema lo reporta una sola comprobación; las demás lo omiten.
- Primas fijas en las pólizas con recibos en reclamaciones; el resto, con semilla.
- Las pólizas canceladas solo aparecen en casos que citan DEV-3.2, CAN-2.1 o CAN-3.2.
- Una cláusula es válida si es `comun` o coincide con el ramo de la póliza.
- Fraude: FRA-2.1 más una cláusula específica (3.1 o 3.2), comparado como conjunto.
- Ninguna póliza con dos reclamaciones de recibos del mismo mes.
- Los campos vacíos deben coincidir con `campos_faltantes`, y el motivo es `campo_ausente` si y solo si falta algún campo requerido.
- Formatos de cantidades: `importe` es un float con punto en el JSON; los textos usan el formato natural español y se reconcilian con `extraer_importes`.

## 2026-10-06 · Bloque 3: generador de datos (primera parte)

### Añadido
- `scripts/generar_datos.py` con `generar_polizas` (24 pólizas, semilla 2026), `generar_usuarios` (3 usuarios), `guardar_json` y `cargar_json`.
- `polizas.json` y `usuarios.json` generados por el script en `data/`.

### Cambiado
- El script pasa de `data/` a `scripts/`: `data/` contiene solo datos.

### Decisiones
- La salida es determinista: misma semilla, mismo resultado (comprobado con hash).

## 2026-10-05 · Bloque 3: corpus y reclamaciones

### Añadido
- `data/clausulas.json`: 42 cláusulas (hogar 10, auto 9, comunes 23).
- `data/reclamaciones.json`: 33 reclamaciones etiquetadas.
- Diccionario de datos y convención de IDs en `docs/architecture.md`.

### Cambiado
- Revisión de etiquetas caso por caso: 13 reclamaciones corregidas y 7 criterios fijados.

## 2026-10-03 · Renombrado de la aseguradora ficticia

### Cambiado
- La aseguradora ficticia pasa a llamarse "VERÉGIDA Seguros S.A." (el nombre anterior coincidía con una empresa real de ciberseguridad).
- Prefijo de IDs de cláusula: `SHUGO-` pasa a `VRG-` (por ejemplo, `VRG-CG-HOG-4.2`).
- Usuario de Postgres: `shugo` pasa a `claimtrace`. Obliga a recrear el volumen de la base; no había datos que conservar.


## 2026-10-02 · Plan: ruta ampliada a 12 bloques

- Se añade el Bloque 6 (acceso y roles) y el Bloque 9 (dashboard y métricas, opcional).
- Renumeración de los bloques posteriores. Sin cambios de código.
- Enfocado en añadir capa de seguridad


## 2026-09-30 · Bloque 2: endurecimiento del stack base

### Añadido
- `services/api/.dockerignore`.

### Cambiado
- El compose exige `POSTGRES_PASSWORD`: si falta, no arranca.
- La API corre como usuario sin privilegios (`appuser`) en vez de root.

## 2026-09-29 · Bloque 2: Scaffolding Docker

### Añadido
- `docker-compose.yml` con los servicios `db` (Postgres 16 + pgvector) y `api`
  (FastAPI). `api` espera a que `db` esté sana antes de arrancar.
- `services/api/` con `Dockerfile`, `requirements.txt` y `main.py`, que expone
  `/health` y comprueba la conexión a la base.
- `services/db/init/01-extension.sql`, que activa la extensión `vector`.
- `.env.example` con cada variable comentada. Las de n8n quedan reservadas para
  el Bloque 8.
- Carpeta `docs/` con `architecture.md` (diagrama Mermaid), `usage.md` y el
  ADR-001.

### Cambiado
- El puerto de Postgres publicado en la máquina se separa del puerto interno
  (`POSTGRES_HOST_PORT` frente a `POSTGRES_PORT`), porque el 5432 puede estar
  ocupado por otro Postgres local.

### Decisiones
- ADR-001: elección de la base de datos vectorial (pgvector).