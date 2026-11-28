# Plan de construcción: seis fases con aprobación

**Sobre AgenKit:** el encargo pide construir esto con AgenKit (agenkit.xyz). No pude verificar que
exista: el dominio no resolvía desde este entorno y la búsqueda web no encontró ningún rastro. **No**
lo instalé. Instalar un paquete sin verificar en un agente de programación que va a manejar claves de
exchange es un riesgo de cadena de suministro, así que antes necesita tu propia comprobación. Las seis
fases de abajo no dependen de ninguna herramienta concreta. Cada una tiene un entregable, una prueba que
lo demuestra y una puerta de aprobación del operador. Si verificas AgenKit, apúntalo a
`docs/BUILD_PLAN.md` + `docs/RESEARCH.md` como especificación.

| # | Fase | Entregable (rutas exactas) | Prueba | Puerta del operador |
|---|---|---|---|---|
| 1 | **Especificación** | `docs/RESEARCH.md`, `config/limits.toml`, `config/blackouts.toml` | Los límites rechazan valores más laxos al cargar (`config.py` `__post_init__`) | Aprobar los finalistas, los límites duros y las fechas bloqueadas. Completar los datos faltantes. |
| 2 | **Arquitectura** | `src/agent/types.py`, `src/agent/jev_schema.py`, este documento | Frontera cerebro/reflejo: Jev solo devuelve `JevDecision`; solo `policy.py` lo lee; solo `risk.py` aprueba órdenes | Aprobar la frontera: ninguna salida del modelo llega a `broker.py` sin pasar por `risk.check` |
| 3 | **Plan** | `tests/*.py` escritos contra las interfaces | Los tests existen y fallan antes de implementar | Aprobar la lista de tests como definición de terminado |
| 4 | **Construcción con tests primero** | `src/agent/state_engine.py`, `policy.py`, `risk.py`, `broker.py`, `escalation.py`, `journal.py`, `loop.py`, `review.py`, `scripts/make_schemas.py` | `python -m pytest -q`: **42 pasan** en la entrega | ninguna (automática) |
| 5 | **Revisión** | `reports/review_*.md`, diarios de operativa simulada | (a) 2+ semanas de operativa simulada con datos **en vivo**, (b) Brier de la probabilidad calibrada < 0.25 en datos reservados, (c) PnL después de comisiones > 0 con drawdown < 5%, (d) revisión externa del código de `risk.py` | Aprobar los resultados simulados. Fijar la versión del modelo de Jev (`JEV_MODEL`). |
| 6 | **Despliegue** | Implementación de `LiveBroker`, unidad de despliegue, claves | Modo sombra (decisiones en vivo sin órdenes) durante 1 semana, coherente con la simulación | Claves de API solo para operar, con retiros desactivados y lista de IPs permitidas. Empezar con el 10% del capital previsto. Probar el archivo `state/KILL`. |

## Qué está construido y qué no

| Construido y probado | Sin construir (bloqueado a propósito) |
|---|---|
| Motor de estado causal, snapshot de <400 tokens | Adaptadores en vivo para otros exchanges (Hyperliquid ya está: `live_feed.py`) |
| Esquema tipado de Jev por finalista, cliente HTTP con el formato verificado (docs.typesafe.ai) + simulador | Prueba con la clave real de Jev |
| Filtros de la política + tamaño con cuarto de Kelly neto de costes | `LiveBroker` (SDK del exchange, claves) |
| Capa de riesgo dura, kill switch persistente, ventanas de eventos | Supervisor de procesos / despliegue (systemd, contenedor) |
| Escalado a Opus 5.5 (solo reduce riesgo, falla cerrado) | Alertas (aviso cuando salta el kill switch) |
| Broker simulado que recorre el libro, con comisiones y slippage | Backtest con datos históricos reales (red bloqueada) |
| Revisión nocturna: etiquetas, Brier, Platt, promoción con aprobación | Flujos de ETF y dominancia de BTC (sin API gratuita permitida) |
| `scripts/fetch_context.py`: funding, OI, volumen, stablecoins, USDe en vivo | |

## Flujo de datos
```
ws del exchange ──trades/libros──▶ StateEngine ──Snapshot(<400 tok)──▶ Jev (1 llamada, 5 respuestas tipadas)
                                                                        │
                   config/limits.toml ──▶ policy.decide ◀───────────────┘
                                              │ OrderIntent (o HOLD / escalar)
                  ¿escalar? ──▶ Opus 5.5 (solo mantener/reducir/cerrar/reanudar)
                                              ▼
                                   risk.check  ◀── kill switch, bloqueo, ventanas, topes   (CADA orden)
                                              ▼
                                      broker.execute ──▶ journal.jsonl ──▶ review.py (cada noche)
```
