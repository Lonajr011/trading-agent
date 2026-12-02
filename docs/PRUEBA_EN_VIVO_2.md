# Prueba en vivo n.º 2 (dinero de mentira) — 2 dic 2026

**Duración:** 115 min (04:08–06:03 UTC) · **Mercado:** Hyperliquid, datos públicos · **Monedas:** BTC, ETH, HYPE, SOL
**Reflejo:** `MockJevClient` (simulado, **sin ventaja real**). Prueba la tubería, no la rentabilidad.

| Dato | Cantidad |
|---|---|
| Operaciones del mercado leídas | 53.261 |
| Fotos del libro de órdenes | 2.248 |
| Datos de contexto | 128 |
| Reconexiones | 3, recuperadas solas |
| Errores del robot | 0 |

## Decisiones (460)
- 449 esperar (en posición 229, dirección neutral 131, calentando 55, dirección no permitida 21, calidad baja 12, flujo tóxico 1).
- 11 entradas propuestas:
  - BTC largo, SOL largo, ETH largo y BTC corto: aprobadas. Las de BTC y ETH fueron recortadas por el límite de tamaño por orden.
  - HYPE largo ×7: **bloqueadas** por el evento de desbloqueo de tokens.
- 1 salida automática: **el stop-loss de BTC saltó** (vendió con pérdida limitada, como debía).

## Resultado
- Capital: 10.000,00 → **9.978,79** (−0,21 %), incluyendo posiciones aún abiertas valoradas al precio final. Interruptor de emergencia: no saltó.
- Repaso nocturno: aún sin decisiones calificables (las operaciones duran hasta 4 h).

## Conclusión
Segunda prueba limpia: 0 errores, límites y bloqueos respetados, y el stop-loss funcionó en vivo por primera vez.
Sigue sin decir nada sobre ganar dinero: el reflejo es simulado.
