# SINTESIS CRUZADA FINAL DE AUDITORIAS — veredicto por estrategia (2026-12-04)

Integra los 5 frentes: A (fixes verificados + hallazgos), B (walk-forward post-fix), C (sensibilidad a params),
D (correlacion top-5), E (specs vs fuentes) + costs.py PARIDAD VERIFICADA + audit.py.

## Top 10 con veredicto integrado

| # | estrategia | neto% | flags | all-in* | walk-forward | veredicto final |
|---|---|---|---|---|---|---|
| 1 | Cutler RSI3-10 QQQ exit sma5 | +1149 | universo_unico,redundante_top5 | 311.9 | COLAPSO | **DESCARTAR (colapso temporal)** |
| 2 | WilliamsR5 QQQ low-close exit sma5 | +710 | slip_fragil,universo_unico,proxy_no_real | 80.6 | ESTABLE | **REEMPLAZAR por willr5_90 real** |
| 3 | golden_cross_200x50_in | +420 | OK | 401.5 | DEGRADADA | **VIGILAR** |
| 4 | bb20_2_trend_exit_upper | +408 | OK | — | DEGRADADA | **VIGILAR** |
| 5 | dip_2down_nosl_all4 | +362 | slip_fragil | 10.4 | ESTABLE | **CANDIDATA (costosa)** |
| 6 | ibs_buy02_exit08_notrend | +344 | slip_fragil | — | ESTABLE | **CANDIDATA** |
| 7 | willr5_90_exit_sma5 | +313 | OK | — | ESTABLE | **CANDIDATA** |
| 8 | rsi2_lvl15_tp8_sl3_hold30 | +290 | winrate_bajo | 89.3 | ESTABLE | **CANDIDATA (costosa)** |
| 9 | cutler_all4_exitsma5 | +265 | slip_fragil | 34.0 | DEGRADADA | **VIGILAR** |
| 10 | rsi2_tp6_sl3_lvl20 | +221 | slip_fragil | 26.2 | ESTABLE | **CANDIDATA (costosa)** |

\* all-in = peor escenario de comision+slippage realista (~0.15%/lado). FIX auditor A: las 6 specs tp_sl
tenian columnas infladas (+34 a +270pp); corregidas con paridad s=0 diff 0.00 vs engine.
Cambios de clasificacion: cutler_qqq_sl3_tp8 Robusto->marginal (+172->+34), rsi2_all4_sl3_tp6 +127->+104,
rsi2_tp6_sl3_lvl20 +58->+26, lvl15 +53->+7, cutler_qqq_sl2_tp6 -6->-13 (muerta).

## Candidatas finales (sobrevivieron a las 5 auditorias)

- **dip_2down_nosl_all4** (+362%, n=2532, dd=44.2%) — WF estable
- **ibs_buy02_exit08_notrend** (+344%, n=2775, dd=48.3%) — WF estable
- **willr5_90_exit_sma5** (+313%, n=1400, dd=23.5%) — WF estable
- **rsi2_lvl15_tp8_sl3_hold30** (+290%, n=1182, dd=59.0%) — WF estable
- **rsi2_tp6_sl3_lvl20** (+221%, n=1526, dd=52.2%) — WF estable

## Descartadas formales

- Cutler RSI3-10 QQQ exit sma5 (+1149%) — colapso/redundancia segun auditorias B/D

## Actualizacion frente C (informe oficial SWEEP_PLATEAU.md, 18:10)

El escaneo de regiones contiguas del auditor C REVISA mi sintesis provisional: rsi2+cutler y dip
son MESETAS ROBUSTAS (no picos), williams es la familia mas fuerte (36/36 positivos), bollinger es
meseta en k_exit=2, cruce meseta con matiz beta. Los unicos acantilados son dimensionales:
poner SL en dip, y k_buy=2.5/n=10 en bollinger. Detalle completo en SENSIBILIDAD_PARAMS.md y SWEEP_PLATEAU.md.

## Hallazgos menores del auditor A (documentados, no afectan leaderboard)

- costs.py sin branch tp_sl/max_hold_days -> CORREGIDO hoy (paridad 7/7 specs diff 0.00).
- ROBUSTEZ_TEMPORAL.md y SWEEP_F.md son pre-gap-fix: sus numeros de SL estan inflados (+11 a +93pp);
  regenerarlos requeriria parchar audit_temporal.py/sweep_f.py (loops locales viejos).
- guide.py dice del golden cross 'no tiene ese trigger' — FALSO desde el fix; corregir texto.
- TP se llenan al nivel exacto sin gap-through pesimista (268/1496 fills con open sobre el nivel);
  impacto empirico neutro (los gaps alcistas permiten re-entrar antes). Asimetria documentada, no bug.
