# Investigación de mercado: régimen + finalistas (a 27-11-2026)

**Cómo se reunió:** la política de red del contenedor bloqueó todas las APIs de mercado (CoinGecko,
DefiLlama, Binance, Bybit, Hyperliquid). Todas las cifras de abajo vienen de resultados de búsqueda web
con la publicación y la fecha indicadas. Las fuentes secundarias no coinciden en algunos puntos, y lo
señalo donde pasa. **Vuelve a sacar cada número de una API primaria antes de la fase 6.** Etiquetas:
**[S]** con fuente, **[E]** mi estimación, **[ESP]** especulación, **[FALTA]** sin verificar (datos a
los que no pude acceder).

---

## 0. Datos en vivo de APIs primarias (28-11-2026, ~07:00 UTC)

Obtenidos directamente de la [API de Hyperliquid](https://api.hyperliquid.xyz/info) (`metaAndAssetCtxs`)
y de DefiLlama ([precios](https://coins.llama.fi), [stablecoins](https://stablecoins.llama.fi),
[comisiones](https://api.llama.fi/summary/fees/hyperliquid)). Se pueden reproducir con
`python scripts/fetch_context.py`. **Estas cifras sustituyen a las de las secciones de abajo donde no coincidan.**

| Activo | Precio | 24 h | Funding 8 h | Open interest (Hyperliquid) | Volumen 24 h (Hyperliquid) |
|---|---|---|---|---|---|
| BTC | $59,826 | -3.0% | -0.0033% | $2,110M | $3,085M |
| ETH | $1,659 | -4.3% | +0.0017% | $989M | $742M |
| HYPE | $63.72 | -3.7% | -0.0001% | $1,204M | $433M |
| SOL | $71.48 | -2.1% | +0.0006% | $290M | $166M |
| AAVE | $93.63 | -2.7% | +0.0082% | $34M | **$6M** |
| ENA | $0.1028 | -3.3% | +0.0097% | $29M | **$8M** |

| Dato | Valor | Cambio |
|---|---|---|
| Oferta total de stablecoins (USD) | $281.3B | -0.4% en 7 días, **-5.4% en 30 días** ($297.5B el 29-10) |
| ETH/BTC | 0.0277 | nuevo mínimo frente al 0.0280 de ayer |
| Ingresos de Hyperliquid, 30 días | $80.96M | confirma la cifra de la investigación ($80.29M) |
| Ingresos de Aave, 30 días | $7.05M | **~$86M anualizados**, frente a ~$134M en junio |
| Oferta de USDe | $4.93B | **+1.0% en 7 días, +8.8% desde el 29-10** ($4.53B) |

### Qué cambia respecto a la investigación de ayer
- **BTC** perdió $60k y ya está a ~4% del mínimo de finales de noviembre ($57.3k). Esa es la línea de invalidación de la tesis larga.
- **SOL** está en $71.48, un **-21% desde los ~$90 del 6 de noviembre**. La divergencia entre actividad y precio se amplía: sigue siendo solo momentum, nunca una compra por valor.
- **HYPE** cotiza a $63.72 (no a los ~$77 citados). Los ingresos se mantienen, así que la valoración por ingresos es más barata que ayer. El desbloqueo sigue bloqueado en código.
- **AAVE:** los ingresos cayeron ~36% anualizados desde junio, y la tesis de recompras depende justo de esos ingresos. Además el volumen en Hyperliquid es de solo $6M/día. **Lo saco de la lista para operar en real**; queda solo en simulación.
- **ENA:** la oferta de USDe **está creciendo**, no bajando, lo que va en contra de la tesis corta (está lejos de los $7.5B, pero la dirección no ayuda). El funding positivo paga un poco a los cortos, pero con $8M/día de volumen el slippage puede comerse esa ventaja. **También queda solo en simulación** hasta que la oferta de USDe vuelva a bajar.
- **Lista para operar en real (cuando toque):** BTC, ETH, HYPE y SOL. AAVE y ENA, solo en simulación.
- **Exchange:** Bybit bloquea por región el acceso desde este entorno, y Hyperliquid sí responde. Comprueba qué exchanges son legales para ti en tu país antes de elegir.
- **Sin cubrir todavía:** dominancia de BTC (CoinGecko devolvió 429 por límite de peticiones) y flujos de ETF (no hay una API gratuita permitida).

---

## 1. Régimen: AVERSIÓN AL RIESGO, acercándose a crisis

| Señal | Lectura | Fuente |
|---|---|---|
| Precio de BTC | ~$61.5k el 27 nov; mínimo de finales de noviembre ~$57.3k | [S] [tedpillows 27 nov](https://tedpillows.substack.com/p/crypto-and-finance-market-report-834), [26 nov](https://tedpillows.substack.com/p/crypto-and-finance-market-report-396) |
| BTC en el mes | alrededor de -21.7%, el peor mes desde 2022 | [S] [24/7 Wall St, 26 nov](https://247wallst.com/investing/cryptocurrency/2026/11/26/why-is-bitcoin-dropping-so-much-5-reasons-behind-its-worst-month-since-2022/) |
| Flujos de ETF spot de BTC | unos -$5.4B en noviembre, descrito como récord mensual | [S] [tedpillows 27 nov](https://tedpillows.substack.com/p/crypto-and-finance-market-report-834) |
| Oferta de stablecoins | unos $282B, desde unos $297-300B un mes antes | [S] misma fuente; [CoinStats](https://coinstats.app/ai/a/latest-news-for-bitcoin) |
| Funding de perpetuos | plano o ligeramente negativo | [S] [tedpillows 27 nov](https://tedpillows.substack.com/p/crypto-and-finance-market-report-834) |
| Open interest | unos $25.2B (exchanges principales) frente a unos $47.5B en futuros de BTC (16 nov, otro método) | [S] misma fuente; [Au79 16 nov](https://martyau79.substack.com/p/16nov2026-crypto-and-macro-liquidity). Los métodos difieren, así que son dos series distintas. |
| ETH | unos $1,726; ETH/BTC 0.0280 | [S] [FXStreet 27 nov](https://www.fxstreet.com/analysis/gold-rebounds-oil-holds-85-and-crypto-tests-a-floor-how-november-ends-and-what-awaits-in-december-202611271019) |
| Dominancia de BTC | entre 56.5% y 59.2% según la fuente | [S] FXStreet / otras, 27 nov |
| Macro | La Fed se reúne el 9 dic; CME FedWatch da en torno a un 99.8% de probabilidad de una **subida de 25pb** | [S] [FXStreet 19 nov](https://www.fxstreet.com/cryptocurrencies/news/bitcoin-crypto-market-remain-subdued-as-hawkish-fed-minutes-reinforce-december-rate-hike-202611190231), 27 nov |

**Lectura [E]:** la liquidez se está drenando: las stablecoins se contraen, el dinero sale de los ETF y la
política monetaria se endurece. El posicionamiento es bajista, pero sin euforia corta (el funding solo es
ligeramente negativo). La subida está descontada, así que el verdadero evento es el dot plot. Este régimen
premia **tamaño pequeño, stops rápidos y mantenerse fuera la mayor parte del tiempo**. Las oportunidades
"asimétricas" existen sobre todo como (a) reversión a la media tras ventas forzadas y (b) cortos en tokens
cuyo mecanismo de captura de valor está lejos de activarse. Por defecto el agente debería estar sin
posición. Los finalistas son una lista de seguimiento con restricciones aplicadas en código, no compras
de convicción.

---

## 2. Finalistas

Seis finalistas, no 10: prefiero entregar menos tesis con datos con fuente que inflar la lista. La
concentración de holders, los usuarios activos y los calendarios completos de desbloqueo son **[FALTA]**
para todos los activos (las APIs on-chain estaban bloqueadas). Complétalos antes de operar cualquier
activo en real.

### BTC: apostar contra la capitulación (ambas direcciones)
- **Tesis [E]:** un mes récord de salidas de ETF, una caída del 21.7% en el mes y un funding plano o
  negativo indican que los vendedores están saturados. Largo solo cuando la venta se absorbe. Corto de
  continuación permitido cuando el flujo coincide.
- **Catalizadores:** FOMC del 9 dic [S] (fecha confirmada; el resultado está descontado, la guía no).
  Cambio de signo en los flujos de ETF [ESP].
- **Captura de valor:** no aplica (activo monetario). Los flujos son los fundamentales.
- **Caso bajista:** las subidas continúan en 2027, la oferta de stablecoins sigue bajando y los
  inversores en ETF siguen reduciendo riesgo. Se rompe el mínimo de finales de noviembre ($57.3k) y se
  abre un vacío mucho mayor. Con el funding cerca de cero no hay combustible para un short squeeze.
- **Invalidación:** cierre diario por debajo del mínimo de finales de noviembre con el OI subiendo y el
  funding volviéndose positivo (cortos nuevos que no cierran), o una contracción de stablecoins que se
  acelera.
- **¿Descontado?** La subida sí. Las salidas son conocidas. La ventaja, si la hay, está en acertar el
  *momento* en que se agota la venta, que es justo lo que un reflejo intradía puede hacer y una narrativa no.

### ETH: rezagado en valor relativo (solo largo, condicionado)
- **Datos:** unos $1,726, ETH/BTC 0.0280 [S, FXStreet 27 nov]. Proporción récord en staking de un 36.5% [S,
  [tradingnews](https://www.tradingnews.com/news/ethereum-price-forecast-eth-usd-defends-1672-as-etf-bleed-hits-8-days-1900-usd-target-in-play), fecha aproximada].
  ETF de ETH: 8 días seguidos de salidas [S, misma fuente].
- **Tesis [E]:** la oferta bloqueada en staking sube mientras el precio marca mínimos relativos de varios
  años. Largo solo cuando ETH supera a BTC en el día.
- **Caso bajista:** ETH/BTC lleva años en tendencia bajista. "Más staking" puede significar "nadie quiere
  vender NI comprar". Las L2 capturan la actividad y la quema de comisiones es baja, así que la captura de
  valor de ETH es débil [E].
- **Invalidación:** nuevo mínimo de ETH/BTC con salidas de ETF aceleradas, o la proporción en staking empieza a bajar.

### HYPE: token con flujo de caja (solo largo, pequeño)
- **Datos:** DefiLlama en 30 días: unos **$105.65M de comisiones / $80.29M de ingresos** [S, [DefiLlama](https://defillama.com/protocol/hyperliquid)].
  Castle Labs: ingresos de 30 días de $77.9M, puesto 3, y el que más valor pasó a los holders [S, [Castle Labs, 24 nov](https://castlelabs.io/research/crypto-revenue-rankings)].
  Alrededor del 99% de las comisiones de perpetuos va al Assistance Fund, que compra HYPE [S, [DefiLlama perps](https://defillama.com/protocol/hyperliquid-perps)].
  Cuota de OI en el T3 del 11.7% frente al 9.6% [S, [The Block, 13 nov](https://theblock.co/news/markets/2026-11-13-hyperliquid-leapfrogs-bybit-kraken-okx-open-interest-q3-positions-grow-440053)].
  El OI cayó a unos $6.5B el 14 nov [S].
- **Captura de valor:** la más directa del sector (las comisiones van a recompras). **Es la única ventaja orgánica de la lista.**
- **Caso bajista:** desbloqueos para el equipo de unos 9.9M HYPE al mes (según las fuentes, hasta noviembre
  de 2027). Se informa que el equipo sacó del staking unos $316M antes del desbloqueo [S, [Analytics Insight](https://www.analyticsinsight.net/news/hyperliquid-open-interest-surges-as-hype-faces-unstaking-pressure)].
  **La fecha del desbloqueo no coincide:** 29 nov frente a 6 dic [S, contradictorias], así que ambas están bloqueadas en `config/blackouts.toml`.
  Los ingresos son procíclicos: si el volumen se hunde, las recompras caen justo cuando el precio las
  necesita. Los DEX de perpetuos competidores son un riesgo.
- **Invalidación:** ingresos mensuales más de un 40% por debajo del ritmo del T3, pérdida de cuota de OI, o tokens desbloqueados que llegan a exchanges.
- **Precio:** $63.72 el 28-11-2026 (Hyperliquid, ver sección 0).

### SOL: actividad frente a valor (ambas direcciones, solo momentum)
- **Datos:** ingresos de apps en el T3 de $299.1M (+48% trimestral); los stakers ganaron $495.0M en el T3;
  entradas a ETP en el T3 de $492.3M [S, [informe T3 de Blockworks/Messari](https://messari.io/report/solana-token-holder-report-q3-2026)].
  Precio de unos $90 el **6 nov** [S]; **$71.48 el 28 nov** (Hyperliquid, sección 0).
- **Tesis [E]:** los fundamentales se separan del precio. Operar solo con flujo confirmado; no es una compra por valor.
- **Caso bajista:** "Récord en todo excepto en lo que les importa a los holders"
  [S, [BeInCrypto](https://beincrypto.com/solana-etf-inflows-record-onchain-activity/)]. Los ingresos de
  las apps se quedan en las apps, no llegan a SOL. Los flujos de ETF de principios de noviembre fueron planos o negativos.
- **Invalidación:** salidas persistentes de los ETP e ingresos de los stakers en descenso trimestral.

### AAVE: recompras en pleno desapalancamiento (solo largo, después de cascadas)
- **Datos:** programa de recompras permanente; el presupuesto bajó de unos $50M a unos $30M al año en marzo de 2026 por menores ingresos de préstamos
  [S, [The Defiant](https://thedefiant.io/news/defi/aave-dao-makes-usd50-million-annual-token-buybacks-permanent)].
  Aavenomics 3.0 ("todos los ingresos a los holders"): **estado poco claro, las fuentes se contradicen** [S]. Ingresos anualizados de unos $134M **a junio de 2026** [S, desactualizado].
- **Tesis [ESP]:** las liquidaciones generan comisiones en las caídas, y las recompras sostienen el precio cuando las cascadas se agotan.
- **Caso bajista:** la demanda de préstamos se hunde en aversión al riesgo, lo que reduce los ingresos que
  pagan las recompras (ya pasó una vez en 2026). Riesgo de cola por deuda incobrable.
- **Invalidación:** evento de deuda incobrable, recompras pausadas o desplome de ingresos.
- **Precio e ingresos actuales:** $93.63; ingresos de 30 días $7.05M (~$86M anualizados). **Solo simulación** (sección 0).

### ENA: sesgo corto (solo corto, el tamaño más pequeño)
- **Datos:** el fee switch solo recompra cuando la oferta de USDe llega a **$7.5B**. La oferta era de unos $4.94B a **mediados de octubre de 2026**
  [S, [KuCoin](https://www.kucoin.com/news/flash/ethena-s-95-buyback-plan-requires-50-usde-supply-growth-to-activate)].
  Desbloqueo del 1 dic de unos $27.9M, alrededor del 2.02% de la capitalización, el mayor de los próximos 30 días [S, [DataWallet](https://www.datawallet.com/token-unlock-calendar)]
  (una fuente dice 2 dic).
- **Tesis [E]:** el catalizador (las recompras) está a un crecimiento de oferta de alrededor del 50%. El
  funding negativo reduce el rendimiento de sUSDe, lo que reduce la demanda de USDe. Es un círculo en
  dirección bajista mientras los desbloqueos añaden oferta.
- **Caso en contra del corto:** short squeeze ante cualquier cambio de signo del funding. La reforma de
  tokenomics (compra a los inversores de capital riesgo, fin de los desbloqueos mensuales para ellos)
  [S, [blog de KuCoin](https://www.kucoin.com/blog/ethena-ena-tokenomics-buyback-vc-unlocks), fecha sin
  verificar] podría eliminar la presión de los desbloqueos. Corto saturado.
- **Invalidación:** la oferta de USDe vuelve a crecer hacia $7.5B, o el funding se mantiene positivo durante un tiempo.

### Considerados y descartados
- **XRP:** la liberación de 1B del escrow el 1 dic es rutinaria, y Ripple volvió a bloquear unos 700M del
  1B de noviembre [S, [CoinTurk](https://en.coin-turk.com/ripple-to-release-final-1-billion-xrp-escrow-of-2026-on-december-1/)].
  Es un no-evento conocido, así que no hay asimetría.
- **Todo lo que solo tiene narrativa y ningún dato de comisiones.** En este régimen, la rotación de
  narrativas es un lujo de liquidez que el mercado no tiene.

---

## 3. Contexto del sector
Solo alrededor del 8.4% de los $2.15B en comisiones de protocolos de 30 días llegó a los holders de tokens [S, [nota de investigación en GitHub, 18 nov](https://github.com/Ricosworks1/governance-research-reports/releases/tag/governance-buyback-surge-revenue-share-gap-20261118);
no independiente, pero coherente con los $177.9M a holders de Castle Labs]. **La mayoría de las historias de
"ingresos" no llegan al token.** Por eso HYPE es la única tesis larga basada en captura de valor, y ENA es
un corto basado en su *ausencia*.
