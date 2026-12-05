# Walk-forward rodante POST-FIX — top-10 loteB (auditoría 2026-12-04)

Re-ejecución del protocolo de `walkforward.py` sobre las 10 estrategias del bundle
`cache/audit_bundles_v2/loteB_top10.json`, **después** de los fixes de hoy (RSI Cutler
auténtico, Williams %R(5) real, golden_cross cruce real, gap-through SL, fees 5bps unificados).

- Protocolo: ventanas puras de test con params fijos — W1 2011-2015 / W2 2016-2020 /
  W3 2021-2026 (idéntico al modo `fixed` del walkforward viejo, que solo cubría las
  estrategias pre-fix de dic 3).
- **Validación independiente**: cada spec se reconstruyó desde la fuente canónica
  (`cache/queue.json` / `catalog.py`) y se re-corrió con `engine.run_strategy` /
  `bb_extra2.make_fns+run_bb_kind`. Nada se tomó del agg del bundle.
- **Caveat de protocolo**: al correr las ventanas como slices puros (idéntico al modo
  `fixed` del walkforward viejo), los indicadores (SMA200, RSI, Bollinger) arrancan en
  frío dentro de cada ventana — el filtro SMA200 de bb20_2_trend no tiene historia antes
  de ~medios de 2011/2017. Es conservador y consistente entre estrategias; un runner con
  warmup desde 2000 daría números levemente distintos en las primeras semanas de cada ventana.
- **Control full-sample**: las 10 reproducen el agg del bundle al decimal (n, ret_net, dd)
  — runners y datos consistentes post-fix.
- Convención leaderboard: `net_geo` = media geométrica entre símbolos de `ret_net`;
  comisión 5 bps/lado; `dd` = máximo DD por símbolo.
- Script: `cache/walkforward_postfix.py` → resultados en `cache/walkforward_postfix_results.json`.

## B&H benchmark (4 ETFs, ventana completa)

| ventana | geo% | dd máx% | SPY | QQQ | DIA | IWM |
|---|---:|---:|---:|---:|---:|---:|
| W1 2011-2015 | **+76.8** | 28.9 | +78 | +114 | +68 | +53 |
| W2 2016-2020 | **+119.8** | 41.1 | +105 | +199 | +100 | +91 |
| W3 2021-2026 | **+91.2** | 35.1 | +114 | +120 | +86 | +53 |

## Resultados por estrategia (net_geo% / dd máx% / n)

| # | estrategia | W1 | W2 | W3 | veredicto |
|---|---|---:|---:|---:|---|
| 1 | Cutler RSI3-10 QQQ exit sma5 (+1149 full) | +71.7 / 9.1 / 87 | **+9.2** / 13.9 / 59 | +94.2 / 6.6 / 109 | **COLAPSO**¹ |
| 2 | WilliamsR5 QQQ low-close exit sma5 (proxy, +710) | +64.6 / 10.4 / 122 | +58.4 / 6.8 / 89 | +90.8 / 15.4 / 142 | ESTABLE² |
| 3 | golden_cross_200x50_in (+420) | +53.3 / 0.5 / 9 | **+5.0** / 41.5 / 9³ | +48.2 / 14.2 / 10 | **DEGRADADA** |
| 4 | bb20_2_trend_exit_upper (+408) | +45.8 / 4.5 / 46 | +47.0 / 29.4 / 46 | **+19.8** / 22.3 / 46 | **DEGRADADA**⁴ |
| 5 | dip_2down_nosl_all4 (+362) | +63.0 / 15.9 / 474 | +21.9 / 44.2 / 423 | +55.5 / 19.3 / 570 | ESTABLE⁵ |
| 6 | ibs_buy02_exit08_notrend (+344) | +33.8 / 13.7 / 487 | +36.7 / 31.0 / 463 | +37.3 / 18.0 / 618 | ESTABLE |
| 7 | willr5_90_exit_sma5 (%R real, +313) | +39.8 / 14.6 / 247 | +22.7 / 22.8 / 188 | +28.8 / 18.9 / 314 | ESTABLE |
| 8 | rsi2_lvl15_tp8_sl3_hold30 (+290) | +53.5 / 14.6 / 189 | +48.9 / 22.5 / 176 | +58.8 / 33.9 / 253 | ESTABLE⁶ |
| 9 | cutler_all4_exitsma5 (+265) | +37.3 / 17.1 / 317 | **+2.3** / 31.0 / 263 | +51.7 / 13.3 / 405 | **DEGRADADA**¹ |
| 10 | rsi2_tp6_sl3_lvl20 (+221) | +52.0 / 15.6 / 243 | +57.5 / 23.2 / 238 | +37.9 / 36.5 / 325 | ESTABLE⁶ |

Reglas de veredicto (explícitas): **ESTABLE** = las 3 ventanas >0 y la peor ≥ +20%.
**DEGRADADA** = todas positivas pero alguna < +20% (o una ventana ≤0 aislada sin caída profunda).
**COLAPSO** = ≥2 ventanas ≤0, o alguna ≤ −15%, o dispersión peor-vs-meJOR > 60 pts.

¹ El #1 del leaderboard **no pasa**: W2 (+9.2%) es un piso de ruido — mediana de trade +0.6%,
máximo +3.7%; el geo anual muestra años negativos (2005/2006: −4.9/−5.3; 2018: −3.5; 2020: −5.1).
El +1149% full-sample está dominado por W3 (+94%) y 2000-2003/2008. Las 3 ventanas son
positivas pero la dispersión (71.7 → 9.2 → 94.2, rango 85 pts) viola el criterio ESTABLE
(peor ≥ +20%) y califica COLAPSO bajo la regla de auditoría; el edge es real en
regímenes de alta volatilidad (2008, 2020-crash-entry, 2022) pero se apaga en mercados
lentos/low-vol. No es "señal muerta" — es "señal de régimen".
² El proxy `lowest_close` n=5 **no es** Williams %R: corre más trades (122-142 vs 61-79 por
ventana) y rinde más (+64.6/+58.4/+90.8). El fix a %R(5) real (`willr5_90_exit_sma5`, fila #7)
es la versión honesta: también estable pero con retornos ~2/3 menores. La fila #2 del
leaderboard sigue luciendo el proxy pre-fix.
³ GC W2: solo 5 trades cerrados en 5 años (−5.5, +18.6, −22.1, −6.5, −37.4) y 4 OPEN
censurados al 31-dic-2020. Solo-realizados el geo sería **−15.5%**; los +5.0 reportados
dependen de marcas no realizadas. n=9 por ventana: estadísticamente vacío. El "fix de spec
muerta a cruce real" la hace ejecutable pero NO la hace robusta — sigue siendo una regla
de ~2 trades/año que en 2016-2018 (mercado lateral post-cruce 2015-16) pierde.
⁴ bb20_2_trend_exit_upper se apaga en el régimen reciente: W3 +19.8% (QQQ incluso −1.9%,
wr cae 89→74). La regla viral "sobrevive 2008/2022 con DD 10%" no replica: su dd real es
22-29% y el edge decae justo en la ventana más reciente.
⁵ dip_2down_nosl_all4 pasa el umbral por poco (peor +21.9) pero su W2 tiene **dd 44.2%**
(IWM −5.8% en la ventana, dd 44%) — mayor que el dd del B&H (41.1). ESTABLE en retorno,
caro en riesgo; sin SL y con 400+ trades/ventana es la más sensible a slippage
(flag `slip_fragil` del bundle: all-in 0.15%/side la deja en +10%).
⁶ rsi2_lvl15_tp8_sl3_hold30 y rsi2_tp6_sl3_lvl20 son los más parejos entre ventanas
(48-59 y 38-58) pero arrastran dd 33.9/36.5 en W3 (QQQ: +17.8/+6.5 con dd ~34-37) —
el TP/SL fijo no corta el drawdown en el bear 2022; winrate ~44-50% confirma que son
estrategias de cola, no de consistencia.

## Comparación contra B&H (benchmark relevante)

**Ninguna estrategia bate al B&H geo en ninguna ventana.** Lo confirmado:

| estrategia | mejor ventana vs B&H esa ventana | dd vs B&H |
|---|---|---|
| Cutler QQQ | W3 +94.2 < +91.2? **sí la supera levemente** (única excepcion marginal) | dd 6.6-13.9 << BH ✓ |
| WilliamsR5 proxy | todas < BH (64.6<76.8, 58.4<119.8, 90.8<91.2) | dd ≤15.4 << BH ✓✓ |
| golden_cross | todas < BH por mucho | W2 dd 41.5 ≥ BH 41.1 ✗ |
| bb20_2_trend_exit_upper | todas < BH | dd 22-29 < BH ✓ |
| dip_2down_nosl_all4 | todas < BH | W2 dd 44.2 > BH 41.1 ✗ |
| ibs / willr5_real / rsi2_* | todas < BH (3-4x por debajo) | mixto: mostly ✓, rsi2 lvl20 W3 dd 36.5 > 35.1 ✗ |

Excepciones de DD que violan la premisa "el DD debe ser menor": golden_cross W2 (41.5 vs
41.1), dip_2down W2 (44.2 vs 41.1, vía IWM sin SL), rsi2_tp6_sl3_lvl20 W3 (36.5 vs 35.1).

## Conclusiones

1. **El top-1 del leaderboard post-fix (Cutler RSI3-10 QQQ, +1149) colapsa en W2** (+9.2%,
   mediana de trade +0.6%). El full-sample engaña: es una estrategia de régimen
   high-vol/reversión extrema que en 2016-2020 apenas respira. Veredicto COLAPSO por
   dispersión interventanas, aunque la señal no es muerta (W1/W3 fuertes).
2. **El golden_cross fixeado hoy sigue sin ser robusto**: ejecutable sí, pero n=9/ventana
   y W2 solo-realizado negativo (−15.5%). El fix resolvió el bug de spec muerta, no la
   fragilidad estructural de la regla.
3. **Los realmente estables post-fix son los de menor brillo**: ibs_buy02_exit08_notrend
   (+34/37/37 — plana como una pared), willr5_90 real (%R(5) auténtico: +40/+23/+29),
   rsi2_lvl15_tp8_sl3_hold30 y rsi2_tp6_sl3_lvl20 (familia RSI2 TP/SL, la misma que el
   walk-forward viejo identificó como única con selección paramétrica fiable).
4. **WilliamsR5 proxy vs real**: la fila #2 del leaderboard (+710) es el proxy
   `lowest_close`, no %R; el fix a la fórmula auténtica (fila #7, +313) reduce retornos
   ~2/3 manteniendo estabilidad. El leaderboard debería degradar o renombrar la fila #2.
5. **Regla confirmada otra vez**: ninguna strategy rule-based bate B&H de forma
   consistente; el único "empate" marginal es Cutler-QQQ en W3 (+94 vs +91) y a 5 años
   eso es ruido. El valor real del pipeline está en el control de DD (la mayoría con
   dd ≤ 20-30% vs BH 29-41%), no en batir al mercado.
