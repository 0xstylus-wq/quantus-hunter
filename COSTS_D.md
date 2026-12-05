# COSTES_D — Stress test de costos (regenerado 2026-12-04, PARIDAD engine verificada)

Motor: `costs.py` -> `cache/costs_results.json`. FIX auditor A: se agrego el branch tp_sl/max_hold_days;
ahora las 7 specs tp_sl reproducen engine.run_strategy con diff 0.00 en el control s=0 (antes divergian

+34 a +270pp y sus columnas all-in estaban infladas). Gap-through alineado con engine.


## 1) Spread estimado (Corwin-Schultz)

| Simbolo | CS diario mediana | p25-p75 | ventana/19 |
|---|---|---|---|
| DIA | -0.007% | [-0.257, 0.242] | 0.628% |
| IWM | -0.009% | [-0.363, 0.349] | 0.985% |
| QQQ | -0.017% | [-0.376, 0.350] | 0.902% |
| SPY | -0.011% | [-0.288, 0.268] | 0.682% |

## 2) Finalistas

| Finalista | 0.05% | 0.10% | 0.20% | muere@0.20% | slip .02 | slip .05 | all-in worst | BE +100% |
|---|---|---|---|---|---|---|---|---|
| Cutler RSI3-10 QQQ exit sma5 | +1149 | +698 | +225 | no | +744 | +369 | +312 | 0.254% |
| WilliamsR5 QQQ low-close exit sma5 | +710 | +337 | +27 | SI | +385 | +125 | +81 | 0.163% |
| golden_cross_200x50_in | +420 | +411 | +395 | no | +414 | +407 | +402 | 2.987% |
| dip_2down_nosl_all4 | +362 | +145 | -31 | SI | +204 | +63 | +10 | 0.116% |
| rsi2_lvl15_tp8_sl3_hold30 | +290 | +190 | +61 | no | +205 | +86 | +89 | 0.163% |
| cutler_all4_exitsma5 | +265 | +136 | -2 | SI | +170 | +71 | +34 | 0.119% |
| rsi2_tp6_sl3_lvl20 | +221 | +119 | +2 | SI | +133 | +36 | +26 | 0.112% |
| rsi2_below_10_x2 | +206 | +108 | -4 | SI | +159 | +102 | +40 | 0.105% |
| cutler_qqq_sl3_tp8 | +200 | +111 | +4 | SI | +137 | +62 | +34 | 0.107% |
| rsi2_all4_sl3_tp6 | +183 | +139 | +71 | no | +167 | +132 | +104 | 0.154% |
| cutler_qqq_sl2_tp6 | +152 | +66 | -28 | SI | +71 | -28 | -13 | 0.078% |
| rsi2_tp6_sl3_lvl15 | +151 | +78 | -10 | SI | +86 | +21 | +7 | 0.083% |

## 3) Veredicto

- **Robustos (all-in >+100%):** Cutler RSI3-10 QQQ exit sma5, golden_cross_200x50_in, rsi2_all4_sl3_tp6
- **Marginales (+0 a +100%):** WilliamsR5 QQQ low-close exit sma5, dip_2down_nosl_all4, rsi2_lvl15_tp8_sl3_hold30, cutler_all4_exitsma5, rsi2_tp6_sl3_lvl20, rsi2_below_10_x2, cutler_qqq_sl3_tp8, rsi2_tp6_sl3_lvl15
- **Muertos (all-in <=0):** cutler_qqq_sl2_tp6
