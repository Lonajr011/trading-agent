# trading-agent

Un agente de trading de cripto 24/7 con una separación estricta entre el modelo y el código:
- **Cerebro (Claude Opus 5.5):** investigación, estrategia, código, revisión nocturna y escalados. Solo puede reducir riesgo.
- **Reflejo (Jev):** una llamada tipada por vela que devuelve régimen / dirección / flujo tóxico /
  calidad del setup / estado de riesgo, cada uno con una probabilidad.
- **El código** controla todos los números: umbrales, tamaño de posición, stops, límites y toda acción con efectos.

**Estado: solo operativa simulada (paper trading).** Consulta `docs/BUILD_PLAN.md` para ver qué está bloqueado antes de operar en real.

## Ejecutar
```bash
pip install -e '.[dev]'            # añade '.[escalation]' para usar Opus
python -m pytest -q                 # 42 tests
python scripts/make_schemas.py      # compila los finalistas -> schemas/*.json
python scripts/make_synthetic.py    # datos sintéticos solo para probar la tubería (no implican ventaja)
python scripts/fetch_context.py > data/context.jsonl   # funding, OI, volumen y stablecoins en vivo
PYTHONPATH=src python -m agent.loop --replay data/synthetic.jsonl --schema schemas/BTC.json
PYTHONPATH=src python -m agent.review run --journal data/journal.jsonl --schema schemas/BTC.json
# simulación con datos reales de Hyperliquid (solo lectura, sin claves):
PYTHONPATH=src python -m agent.live_feed --symbols BTC ETH HYPE SOL --minutes 60
```
Jev real: define `TYPESAFE_API_KEY` (clave de console.typesafe.ai/keys) y pasa `--jev http`. El formato
de petición está verificado contra docs.typesafe.ai (28-11-2026). Antes de operar en real, fija una
versión concreta del modelo con `JEV_MODEL=jev-1.14.0`. Escalado a Opus: configura las credenciales de Anthropic y pasa `--opus`.

## Emergencia
`touch state/KILL` bloquea al instante todo riesgo nuevo (las órdenes que solo reducen siguen
permitidas, así que las posiciones se cierran). Un disparo automático por drawdown escribe
`state/latched.json` y se mantiene tras reinicios. Para quitarlo: borra `state/KILL` y llama a
`RiskManager.operator_reset(<ts_ms de latched.json>)`.

## Estructura
| Ruta | Función |
|---|---|
| `config/limits.toml` | Límites duros (15% de drawdown máximo, 3% de pérdida diaria, topes). Rechaza valores más laxos. |
| `config/blackouts.toml` | Sin riesgo nuevo durante las ventanas del FOMC y de desbloqueos |
| `src/agent/state_engine.py` | Libro de órdenes + trades → snapshot numérico causal, de menos de 400 tokens |
| `src/agent/jev_schema.py` | Preguntas tipadas, esquema por activo, validación de respuestas |
| `src/agent/jev_client.py` | Cliente HTTP de Jev (falla cerrado) + simulador determinista |
| `src/agent/policy.py` | Filtros (q≥2, p>0.80, safe, flujo no tóxico), cuarto de Kelly neto de costes |
| `src/agent/risk.py` | Kill switch, bloqueo persistente, drawdown/pérdida diaria, topes, límite de órdenes, ventanas de eventos |
| `src/agent/escalation.py` | Veredicto estructurado de Opus 5.5, con límite de llamadas, solo reduce riesgo |
| `src/agent/broker.py` | Broker simulado (recorre el libro + comisiones + slippage); el broker real está bloqueado |
| `src/agent/loop.py` | Bucle de eventos, stops y take-profits en código, registro en el diario |
| `src/agent/live_feed.py` | Datos en vivo de Hyperliquid por websocket (solo lectura), grabación de la sesión |
| `src/agent/context_feed.py` | Funding, OI, volumen, stablecoins y USDe desde APIs públicas |
| `src/agent/review.py` | Etiquetado nocturno, Brier score, ajuste de Platt, promoción con aprobación |
| `docs/RESEARCH.md` | Régimen, finalistas, casos bajistas, invalidación, fuentes |
| `docs/RUNBOOK.md` | Calendario de 24 h y el ciclo nocturno |

El código y sus comentarios están en inglés.
