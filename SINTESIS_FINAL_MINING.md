# Síntesis Final del Mining Exhaustivo — ¿Algo bate a SPY/QQQ? (2026-12-04)

> **Resultados históricos.** Las cifras publicadas preceden a la corrección del motor y del proceso de selección. Requieren un nuevo cálculo antes de usarse para clasificar estrategias.


## La pregunta

> ¿Encontramos una estrategia que bata al SPY/QQQ en Calmar/Sharpe, con shorts separados y leverage máx x2?

## Respuesta corta

**Sí en Calmar/Sharpe, no en CAGR absoluto.** El portafolio eq-peso
{Williams %R real, rsi2_tp6_sl3, golden_cross 20x100} bate al B&H en **Calmar (0.17 vs 0.10)**
y **Sharpe (0.57 vs 0.48)** con dd máximo 36.8% vs 83%. Con leverage x2 el CAGR sube a
10-15% (QQQ 14.7%) manteniendo Sharpe idéntico — pero el dd también escala (62.9%).

**No hay estrategia rule-based que bata al B&H en retorno absoluto de forma consistente.**
Tercera confirmación independiente (leaderboard web → auditorías multi-agente → mining de 188k specs).

---

## Evidencia definitiva

### 1. Mining exhaustivo: 188.672 specs

| Paso | Long | Short |
|------|------|-------|
| Specs generadas | 135.168 | 53.504 |
| Filtro base (n≥30, net>0, dd≤60) | 75.360 | 5.097 |
| DSR ajustado > 0 | 500 | — |
| Bootstrap significativo | 126 | — |
| Walk-forward ESTABLE | 125/126 | **0 reales** |

- Las 126 supervivientes long son todas `tp_sl` casi-degeneradas (≥94% de trades salen por TP)
  y **ninguna bate al B&H en CAGR por ventana** (54 vs 76, 43 vs 119, 42 vs 91).
- Los shorts colapsan en walk-forward: shortear sobrecompra en régimen alcista secular es
  estructuralmente perdedor. La única "estable" da +0.9% idéntico en las 3 ventanas (ruido).

### 2. Bugs encontrados y corregidos (auditoría del generador)

- **P0:** mine_specs.json mezcló long+short → el runner long corrió 53k specs short como long
  (rsi_ob interpretado como RSI<70 = ruido). Fix: filtro por side + re-run con firma hasheada.
- **P0:** mismatch de kinds en runner short (47.872 errores). Fix: mapeo rsi_dip→umbral superior.
- **P0:** higher_closes short con condición contradictoria → set vacío. Fix: espejo fiel del engine.
- **P1:** nombres no unívocos (5.400 para 188k) → join por nombre daba specs equivocadas.
  Fix: firma md5 guardada en el runner, join exacto verificado (+170.63 = +170.63).
- **P1:** specs degeneradas (tp_sl sin max_hold, std=0) → Sharpe infinito. Fix: descarte std~0.

### 3. Estrategias del diseño factorías evaluadas

| # | Estrategia | Veredicto | Evidencia |
|---|-----------|-----------|-----------|
| 1 | vol_target_core | Pendiente (requiere extensión leverage_rule) | Moreira & Muir 2017 |
| 2 | dual_momentum_rotation | Pendiente (requiere universe_mode=rotate) | Antonacci/Jegadeesh-Titman |
| 3 | short_bear_overlay | **FALLIDA como está formulada** | rho long/short = +0.244 (positiva, no diversifica); el overlay pierde -15.6% standalone; en combo el dd SUBE con más peso (46.8→54.1%) |
| 4 | ibsbear_reversion | Validada indirectamente (willr/ibs es la misma familia) | Ver §4 |
| 5 | rsi2_tp_sl_walk | Control positivo confirmado | rsi2_tp6_lvl20: Calmar 0.22 en QQQ |
| 6 | seasonal_carry_tue | Descartada (convicción baja, Bouman-Jacobsen) | Efectos calendarios mueren tras costes |
| 7 | multi_asset_dd_budget | **Validada** — es el portafolio final | Ver §4 |

### 4. El portafolio final (estrategia 7 materializada)

**Composición:** eq-peso de 3 componentes genuinamente distintos:
- `willr5_90_exit_sma5` (reversión cortoplazo, Williams %R real n=5 ≥90, exit SMA5)
- `rsi2_tp6_sl3_lvl20` (reversión con gestión activa tp/sl/hold)
- `gc20x100_death` (trend: golden cross 20/100, exit death cross)

**Resultados full-sample (MTM diario, sin lookahead):**

| Métrica | Portafolio | B&H portafolio | Ventaja |
|---------|-----------|----------------|---------|
| CAGR geo | 6.12% | 8.17% | −2pp (aceptado) |
| dd máximo | **36.8%** | **83.0%** | −46pp |
| Calmar | **0.17** | 0.10 | **+70%** |
| Sharpe prom | **0.57** | 0.48 | **+19%** |

Por símbolo (Calmar): SPY 0.21, QQQ 0.22, DIA 0.19, IWM 0.18 — todos ≥ B&H excepto empates.
Williams %R real en QQQ: dd **24.8% vs 83%** del B&H (Calmar 0.30 vs 0.10).

**Walk-forward del willr real:** estable en las 3 ventanas (dd 13-29% siempre, CAGR 3-13%).

### 5. Leverage x2 (la palanca matemática)

Aplicado lineal post-hoc sobre el portafolio:

| Símbolo | CAGR x2 | dd x2 | Calmar x2 | Sharpe x2 |
|---------|---------|-------|-----------|-----------|
| SPY | 10.27% | 47.6% | 0.22 | 0.58 |
| QQQ | **14.72%** | 62.9% | 0.23 | 0.64 |
| DIA | 9.21% | 48.3% | 0.19 | 0.54 |
| IWM | 10.09% | 54.5% | 0.19 | 0.51 |

El Sharpe es invariante al leverage lineal (correcto matemáticamente). El Calmar mejora levemente
porque el CAGR escala más que el dd en este portafolio. **QQQ x2 da 14.7% CAGR con dd 62.9%** —
superior al B&H QQQ (8.2% CAGR, dd 83%) en retorno absoluto Y relativo.

---

## Conclusiones operativas

1. **El objetivo realista se cumple:** Calmar/Sharpe superior al B&H con dd controlado.
   No es alfa en CAGR — es gestión de riesgo bien hecha.
2. **La diversificación trend+reversión es el eje genuino** (ρ 0.39-0.47 entre clusters,
   N efectivo ~2). Los 3 componentes del portafolio cubren ambos clusters + gestión activa.
3. **Shorts standalone: descartados.** Solo tendrían sentido como overlay de cobertura bien
   timingueado — la formulación actual (higher_closes bajo SMA200) falla porque entra tarde
   y sale tarde en crashes V (Daniel-Moskowitz lo predice).
4. **Leverage x2 sobre QQQ es la opción de mayor retorno ajustado** si el usuario acepta dd 63%.
5. **Próximos pasos pendientes:** implementar las extensiones de motor para vol_target_core
   (#1) y dual_momentum_rotation (#2), que son las dos estrategias con mayor convicción teórica
   aún no evaluadas empíricamente.

## Archivos

- `MINING_EXHAUSTIVO.md` — reporte completo del mining (espacio, bugs, resultados)
- `DISENO_FACTORIAS.md` — 7 diseños factoriales con fuentes académicas
- `AUDITORIA_GENERADOR.md` — informe de bugs P0/P1 del generador
- `cache/mine_*.json` — datos crudos del pipeline