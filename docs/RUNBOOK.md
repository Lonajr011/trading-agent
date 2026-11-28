# Manual de operación: el ciclo de 24 h

| UTC | Qué | Quién |
|---|---|---|
| continuo | `agent.loop` por activo: stops en cada libro, una decisión de Jev en cada vela, comprobación de riesgo en cada orden | código + Jev |
| cuando se activa | Confianza de Jev < 0.60 o régimen = crisis → veredicto de Opus 5.5 (máx. 4/h, 10 min de espera por activo) | Opus |
| 23:30 | Rotar `data/journal.jsonl` → `data/journal-AAAAMMDD.jsonl` | cron |
| 23:35 | `python -m agent.review run` por activo → `reports/`, `schemas/proposals/` | cron |
| 23:45 | **Pasada opcional del cerebro:** Opus lee los "fallos con alta confianza" del informe y propone un texto nuevo de `thesis` / `invalidation` como PR contra `scripts/make_schemas.py`. Nunca edita `config/`. | Opus → PR |
| mañana | El operador lee el informe. Si el Brier mejoró en los datos reservados: `python -m agent.review promote ... --i-approve`; fusionar cualquier PR de texto del esquema después de que pase `pytest` | **puerta del operador** |
| semanal | Actualizar los datos faltantes en `docs/RESEARCH.md`; volver a verificar las fechas bloqueadas | operador + Opus |

## Por qué la promoción no es automática
Un ciclo que reescribe su propio esquema de decisión cada noche sin una persona en medio se va a
sobreajustar al ruido del día anterior, y nadie lo notará hasta el drawdown. El proceso nocturno hace
todo el trabajo (etiquetas, Brier, ajuste de Platt, propuesta), así que la aprobación cuesta unos dos
minutos. El comando `promote` además rechaza cualquier propuesta que cambie un parámetro de riesgo
(`allowed_directions`, topes, stops).

## Cómo leer la revisión
- `brier_raw_holdout` frente a `brier_platt_holdout`: el calibrador ajustado debería mejorar al valor
  bruto. Si los dos están por encima de 0.25, el reflejo es peor que lanzar una moneda en ese activo.
  Deja de operarlo.
- `hit_rate_taken` frente a `hit_rate_missed`: si las operaciones ejecutadas no superan a las que los
  filtros descartaron, los filtros no aportan nada.
- Las etiquetas de velas consecutivas se solapan mucho, así que **el tamaño de muestra efectivo es
  mucho menor que `n_labeled`**. Trata 200 etiquetas como unas 20-40 observaciones independientes.
