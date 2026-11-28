# Prueba en vivo n.º 1 (dinero de mentira) — 28 nov 2026

**Duración:** 110 minutos (07:02–08:52 UTC) · **Mercado:** Hyperliquid, datos públicos · **Monedas:** BTC, ETH, HYPE, SOL
**Reflejo:** `MockJevClient` (simulado, **sin ninguna ventaja real**). Esto prueba la *tubería*, no si se gana dinero.

## Qué recibió el robot
| Dato | Cantidad |
|---|---|
| Operaciones del mercado leídas | 45.445 |
| Fotos del libro de órdenes | 2.104 |
| Datos de contexto (funding, OI, etc.) | 128 |
| Reconexiones (el servidor devolvió 502 o cortó) | 9, todas recuperadas solas |
| Errores dentro del robot | 0 |

## Qué decidió (432 decisiones, una por minuto y moneda)
- 424 veces **esperar** (dirección neutral 159, ya en posición 181, calentando los primeros 15 min 57, dirección no permitida 21, calidad baja 4, flujo tóxico 2).
- 8 veces **quiso entrar**:
  - SOL corto → aprobado.
  - BTC largo → aprobado pero **recortado a la mitad** por el límite de tamaño por orden.
  - HYPE largo ×6 → **rechazado las 6 veces** por el bloqueo de evento (desbloqueo de tokens de HYPE 29 nov / 6 dic).

## Resultado
- Capital: 10.000,00 → **9.997,61** (−0,02 %, sobre todo comisiones). Interruptor de emergencia: no saltó.
- Las 2 posiciones seguían abiertas al terminar (su plazo máximo es 4 h).
- Repaso nocturno: **0 decisiones calificables**; la prueba fue más corta que el horizonte de las operaciones. Hacen falta ≥200 para recalibrar.

## Conclusión
La parte técnica funciona en vivo: aguanta cortes de conexión, respeta todos los límites y el bloqueo de eventos.
**No dice nada sobre si ganaría dinero**: el reflejo es simulado. El siguiente paso es usar Jev de verdad (clave de TypeSafe) durante 2+ semanas en papel.

Grabación completa para repetirla: `data/tapes/tape-20261128-070248.jsonl.gz` y `data/tapes/journal-20261128-070248.jsonl.gz`.
