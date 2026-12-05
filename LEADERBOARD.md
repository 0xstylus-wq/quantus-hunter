# Caza de estrategias — Leaderboard v6 (2026-12-04, mining exhaustivo 188k specs cerrado)

> **Resultados históricos.** Las cifras publicadas preceden a la corrección del motor y del proceso de selección. Requieren un nuevo cálculo antes de usarse para clasificar estrategias.
>
> **Re-cálculo ejecutado 2026-12-05** con el motor corregido y datos canónicos versionados: ver [REEVALUACION_2026-12-05.md](REEVALUACION_2026-12-05.md). Resumen: 9/10 veredictos WF sobreviven (con dd MTM mayores), `dip_2down_nosl_all4` pasa a DEGRADADA, las 126 supervivientes caen de Calmar ≤23.9 a ≤0.242 y el gc10x200 "reina" colapsa (artefacto de look-ahead). Las cifras de abajo NO fueron actualizadas: son histórico.


Pipeline: descubrimiento web -> specs declarativas -> engine.py (fuente unica del loop, gap-through) -> auditoria flags -> stress de costos top-15 (FIX tp_sl/max_hold_days: paridad s=0 diff 0.00) -> walk-forward post-fix -> **mining exhaustivo 188.672 specs** (ver MINING_EXHAUSTIVO.md + SINTESIS_FINAL_MINING.md).

**Veredicto del mining (v6):** ninguna regla bate al B&H en CAGR absoluto (3ra confirmacion independiente). El portafolio eq-peso {willr5_real, rsi2_tp6_sl3, gc20x100} SI bate en Calmar (0.17 vs 0.10) y Sharpe (0.57 vs 0.48) con dd max 36.8% vs 83%. Shorts standalone: descartados (0 estables en walk-forward). Leverage x2 sobre QQQ: CAGR 14.7%, dd 62.9%, Sharpe 0.64.

**Veredictos walk-forward**: ESTABLE = 3 ventanas >0 y peor >=+20 | DEGRADADA = alguna <+20 | COLAPSO = dispersion >60pts o ventana <=-15.

## Top 15 por retorno neto

| # | estrategia | n | win% | neto% | DD% | OOS% | flags | all-in ~0.15%/side | walk-forward |
|---|---|---|---|---|---|---|---|---|---|
| 1 | spec::Cutler RSI3-10 QQQ exit sma5 | 448 | 70 | **+1149** | 24 | 112.1 | universo_unico,redundante_top5 | 311.9 | COLAPSO |
| 2 | spec::WilliamsR5 QQQ low-close exit sma5 | 617 | 68 | **+710** | 34 | 220.8 | slip_fragil,universo_unico,proxy_no_real | 80.6 | ESTABLE |
| 3 | en_cross_200x50_in | 64 | 69 | **+420** | 42 | 72.4 | OK | 401.5 | DEGRADADA |
| 4 | _2_trend_exit_upper | 225 | 83 | **+408** | 29 | 107.6 | OK | — | DEGRADADA |
| 5 | spec::dip_2down_nosl_all4 | 2532 | 69 | **+362** | 44 | 96.1 | slip_fragil | 10.4 | ESTABLE |
| 6 | buy02_exit08_notrend | 2775 | 66 | **+344** | 48 | 97.2 | slip_fragil | — | ESTABLE |
| 7 | r5_90_exit_sma5 | 1400 | 72 | **+313** | 24 | 59.4 | OK | — | ESTABLE |
| 8 | spec::rsi2_lvl15_tp8_sl3_hold30 | 1182 | 42 | **+290** | 59 | 147.2 | winrate_bajo | 89.3 | ESTABLE |
| 9 | spec::cutler_all4_exitsma5 | 1747 | 68 | **+265** | 31 | 55.7 | slip_fragil | 34.0 | DEGRADADA |
| 10 | spec::rsi2_tp6_sl3_lvl20 | 1526 | 46 | **+221** | 52 | 128.2 | slip_fragil | 26.2 | ESTABLE |
| 11 | _below_10_x2 | 194 | 74 | **+206** | 21 | 51.8 | slip_fragil,universo_unico | 39.5 | — |
| 12 | spec::cutler_qqq_sl3_tp8 | 354 | 40 | **+200** | 47 | 152.3 | winrate_bajo,slip_fragil,universo_unico | 34.1 | — |
| 13 | _all4_sl3_tp6 | 666 | 50 | **+183** | 24 | 80.7 | OK | 104.4 | — |
| 14 | spec::cutler_qqq_sl2_tp6 | 419 | 35 | **+152** | 40 | 85.4 | winrate_bajo,slip_fragil,universo_unico | -13.2 | — |
| 15 | spec::rsi2_tp6_sl3_lvl15 | 1370 | 46 | **+151** | 55 | 107.8 | slip_fragil | 7.3 | — |

## Veredicto consolidado

- **Robustas a costos y sin colapso WF (45):**
  - en_cross_200x50_in (+420%)
  - _2_trend_exit_upper (+408%)
  - buy02_exit08_notrend (+344%)
  - r5_90_exit_sma5 (+313%)
  - _all4_sl3_tp6 (+183%)
  - 3down_nofilter (+140%)
  - 2down_above200 (+128%)
  - r90_exit_sma10 (+118%)
- **Muertas a costos realistas:** spec::cutler_qqq_sl2_tp6
