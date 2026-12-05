# ClaimTrace

🚧 En construcción. Proyecto de portfolio, por bloques; el estado de cada uno está abajo.

Agente de IA agentic para el triage de reclamaciones de una aseguradora ficticia (VERÉGIDA Seguros S.A.), con RAG sobre políticas y condiciones generales. La trazabilidad y la auditoría están integradas desde el diseño: cada decisión cita la política que la respalda, pasa por revisión humana registrada y, si faltan datos, el agente no decide y escala.

> Todos los datos del proyecto (clientes, pólizas, cláusulas y reclamaciones) son ficticios.

## Stack
Python · LangChain · LangGraph · Docker · n8n · Postgres + pgvector

## Estado
- [x] Bloque 1: Caso de negocio
- [x] Bloque 2: Scaffolding Docker
- [x] Bloque 3: Datos de prueba  (VERÉGIDA Seguros S.A. y todos los datos son ficticios.)
- [ ] Bloque 4: RAG de políticas y condiciones generales
- [ ] Bloque 5: Agente de triage
- [ ] Bloque 6: Acceso y roles
- [ ] Bloque 7: LangGraph + trazabilidad
- [ ] Bloque 8: n8n (integración)
- [ ] Bloque 9: Dashboard y métricas (opcional, se valorará más adelante)
- [ ] Bloque 10: Testing del stack Docker completo
- [ ] Bloque 11: Documentación 
- [ ] Bloque 12: Pitch

Hoja de ruta por fases y criterios de «hecha»: [docs/roadmap.md](docs/roadmap.md).
Decisiones de diseño: [docs/decisions/](docs/decisions/). Arquitectura: [docs/architecture.md](docs/architecture.md).

## Alcance
El MVP decide a qué equipo va cada **reclamación de cliente** (cobro indebido, disputa de recibo o cancelación de póliza) o se abstiene cuando faltan datos. No tramita siniestros ni decide si una póliza cubre un daño. La decisión de cobertura y la ingesta de PDF están previstas como ampliación tras la Fase 3 del Roadmap. Definiciones de los términos en el [glosario](docs/architecture.md#glosario).

## Evaluación
Estado (5 dic 2026): medida la **recuperación de cláusulas** (Bloque 4, RAG); el enrutado y la abstención siguen pendientes. Con k = 6, el recall medio es 0,75 en desarrollo (14 casos medibles) y 0,64 en evaluación (6 casos medibles). La relevancia de la búsqueda ordena bien las cláusulas, pero no basta para decidir cuándo abstenerse: resolverlo es condición de cierre del Bloque 5 (agente de triage). Método, resultados y límites en [docs/evaluation.md](docs/evaluation.md). Son indicativas, no estadísticas: las etiquetas las fija una sola persona.

## Licencia

Proyecto de portfolio. Todos los derechos reservados salvo que se indique lo contrario. Todos los datos son ficticios.