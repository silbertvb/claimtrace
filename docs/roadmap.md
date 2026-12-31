# Roadmap de ClaimTrace

Los bloques son los del [README](../README.md); las decisiones
de diseño, los ADR de [`decisions/`](decisions/).

## Criterio de Orden

ClaimTrace es un sistema de IA auditable para el triage de reclamaciones de una
aseguradora ficticia (VERÉGIDA Seguros S.A.). Lo planteo para demostrar que sé
diseñar, construir, evaluar, asegurar y explicar un sistema de IA empresarial, no
para acumular funcionalidades. Por eso he ordenado el trabajo así: primero un
caso concreto que funcione de extremo a extremo, después medirlo y auditarlo, y
solo entonces ver si las piezas de confianza se pueden reutilizar fuera de
seguros. Esto último es una hipótesis que la Fase 6 pondrá a prueba, no algo ya
demostrado.

**Principio fijo:** si la evidencia no basta para decidir con fiabilidad, el
sistema no inventa: se abstiene y escala el caso a una persona.

**Cadena que recorre cada caso:** reclamación → evidencia → decisión → revisión
humana → auditoría.

![Flujo de ClaimTrace de extremo a extremo (ejemplo ilustrativo)](img/claimtrace-piramide-minto-flujo-e2e.png)

*Flujo objetivo del MVP (Fases 0 a 3), con un caso ilustrativo ficticio. Versión del 11 de octubre de 2026. A esa fecha solo están implementados los Bloques 1 a 3; el resto está previsto y el diagrama puede cambiar a medida que se cierren los bloques. Los cambios se registran en el [CHANGELOG](../CHANGELOG.md).*

## Alcance

- **Qué decide el MVP:** a qué equipo va cada reclamación (`atencion_cliente`,
  `reclamaciones_formales`, `fraude`, `compliance_revision`) y cuándo debe
  abstenerse. No decide si una póliza cubre un siniestro.
- **Ampliaciones posteriores a la Fase 3:** decisión de cobertura (con
  exclusiones) e ingesta de documentos PDF. Cada una tiene su punto de decisión
  (ver más abajo).
- **Los datos son ficticios.** Las métricas se calculan sobre 33 casos etiquetados
  por una sola persona, así que son indicativas, no estadísticas.

## Fases

| Fase | Qué entrega | Bloques | Cómo se da por hecha | Estado |
|---|---|---|---|---|
| **0 · MVP fundacional** | Flujo de extremo a extremo con `docker compose up`: corpus en la base, recuperación de cláusulas, clasificación del destino y recomendación | 1, 2, 3 (hechos), 4, 5 | El sistema levanta con un solo comando y enruta los 33 casos de prueba, citando cláusulas | 🟡 En curso (Bloques 1 a 3 cerrados) |
| **1 · Triage explicable** | Destino, cláusulas citadas con su texto, abstención con motivo, confianza y ranking de evidencias | 4, 5 | Cada decisión muestra qué evidencia la sostiene; la recuperación y el enrutado se miden contra las etiquetas | ⬜ |
| **2 · Orquestación y revisión humana** | Flujo en LangGraph con estado compartido, umbrales de confianza, escalado y aprobación o rechazo por una persona | 6, 7 | Un caso de baja confianza llega a una persona y su resolución queda registrada | ⬜ |
| **3 · Auditoría, seguridad y evaluación** | Registro de auditoría, autenticación con roles, controles de seguridad de IA y evaluación publicada | 6, 7 y `evaluation/` desde el 4 | Resultados de evaluación (incluidas las pruebas adversarias) publicados en el README y reproducibles con un comando; el registro de auditoría rechaza modificaciones con el rol de la aplicación | ⬜ |
| **4 · Producción mínima** | Pruebas automáticas, integración continua, registros, integración con n8n y, si hay tiempo, dashboard | 8, 9 (opcional), 10 | El stack completo se prueba de forma automática | ⬜ |
| **5 · Núcleo reutilizable** | Separar la capa de seguros del núcleo genérico (Evidence, Decision, Approval, AuditEvent, Agent, AgentRun) | Fuera de los 12 bloques | La lista de «deuda de dominio» de `architecture.md` queda resuelta | ⬜ |
| **6 · Validación multidominio** | Casos pequeños fuera de seguros (alerta de blanqueo, solicitud de préstamo, revisión de contratos) sobre el mismo núcleo | Fuera de los 12 bloques | El núcleo funciona sin cambios de fondo en al menos un dominio distinto | ⬜ |

Los Bloques 11 (documentación) y 12 (pitch) son transversales y cierran el
proyecto.

Las fases posteriores a la 6 dependen de que la Fase 6 salga bien y no se
planifican aquí.

Un bloque puede contribuir a más de una fase: la columna «Bloques» indica dónde
se construye lo que cada fase entrega (por ejemplo, el 6 da los roles que la
Fase 2 necesita para la aprobación humana y la Fase 3 para la seguridad).

## Medida obligatoria para cerrar cada bloque

La evaluación no tiene un bloque propio: se construye a la vez que lo que mide,
con el código en `evaluation/` (fuera de `services/api/`, tratando al sistema
como caja negra por HTTP). Un bloque no se cierra sin su medida.

| Bloque | Medida |
|---|---|
| 4 · RAG | Calidad de recuperación frente a las cláusulas esperadas; reindexar tras cambiar una cláusula actualiza su registro (el hash cambia) sin duplicarlo |
| 5 · Agente de triage | Precisión de enrutado y de abstención; el agente solo afirma lo que sostiene la evidencia. No se cierra sin una estrategia de abstención demostrada con casos negativos (la relevancia de la búsqueda sola no basta; ver [evaluación](evaluation.md)) |
| 6 · Acceso y roles | Pruebas 401/403 y rol revalidado en la base para las acciones sensibles |
| 7 · LangGraph y trazabilidad | Tasa de escalado y de decisiones corregidas por una persona; pruebas adversarias (inyección en el texto, información contradictoria, preguntas fuera de alcance) con su medida |
| 10 · Testing del stack Docker completo | La evaluación, incluidas las pruebas adversarias, se ejecuta de forma automática |

## Reglas de arquitectura

- **Núcleo genérico:** Evidence, Decision, Approval y AuditEvent no llevan campos
  de seguros. Lo propio del dominio (póliza, importe, ramo) va en los datos de la
  reclamación. Ver [ADR-003](decisions/003-generic-core.md).
- **n8n y LangGraph:** toda decisión y escalado viven en LangGraph y se registran
  en la auditoría. n8n solo transporta: recibe la reclamación y notifica lo que
  la API ya decidió, sin umbrales ni reglas de negocio.

## Puntos de decisión

| Cuándo | Qué se decide |
|---|---|
| Al decidir la estrategia de abstención (Bloque 5) | Si `/retrieve` sigue devolviendo siempre las k mejores. La herramienta de medida trata una respuesta sin evidencias como un error; si pasan a filtrarse, hay que revisarlo |
| Al cerrar la Fase 3 (y como tarde antes de la Fase 6) | Si se añade la ingesta de PDF. El corpus actual está en JSON y cada cláusula conserva su identificador; un adaptador de entrada podría asignarlo a cada trozo de un PDF sin tocar el RAG ni la evaluación |
| Al cerrar la Fase 3 | Si se añade la decisión de cobertura, con exclusiones, sobre el mismo núcleo |
| Al crear el reparto de evaluación de un segundo dominio (Fase 6) | Qué comprueba la herramienta que reparte los casos. Las reglas de `evaluation/particionar.py` son del dominio de seguros y no se heredan |
| Al cerrar la Fase 6 | Si el proyecto continúa más allá del portfolio y con qué alcance |

## Qué queda fuera por ahora

- Multi-tenant y gestión completa de usuarios. El dashboard (Bloque 9) es
  opcional y solo se hace si sobra tiempo dentro de la Fase 4.
- Cualquier cumplimiento normativo declarado: antes de afirmarlo habría que
  verificar qué regulación aplica realmente a este caso.