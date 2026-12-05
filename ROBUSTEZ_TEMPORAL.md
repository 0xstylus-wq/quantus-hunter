# Auditoría de robustez temporal y por régimen — estrategias engine-style sobre SPY/QQQ/DIA/IWM (2000–2026)

**Subagente risk / Thoroughness: very thorough.** Scripts: `hunting/audit_temporal.py` (réplica del motor con trades expuestos), `hunting/analyze_temporal.py`, `hunting/analyze_extra.py`. Trades crudos: `hunting/cache/robustez_trades.json`.

**Validación de la réplica:** las 10 estrategias reimplementadas reproducen EXACTAMENTE n, win-rate y ret_net del dossier (Cutler +448.1/n127/wr78.0; WilliamsR5-QQQ +710.3/n617; IBS +120.3/n478; rsi2_below_10 +79.5/n194; sma200_pullback_3down +61.0/n820 — valores post-fix del engine actual). Convenciones replicadas: señal en cierre i → entrada open i+1, salida apertura tras cruce SMA con `sma[j-1]`, SL contra low inclusive (SL gana a TP), comisión 5 bps/lado (10 bps IBS por correr el runner bb2), una posición por símbolo.

**Convención de lectura anual:** P&L del año = media geométrica de las curvas compuestas por símbolo activas ese año (% sobre capital desplegado; NO es retorno sobre capital total — ver columna exposición). Vol-regime: realizada 20d anualizada del propio ETF en la fecha de señal (stress >20%, extremo >35%).

---

## 1. RECORRIDO ANUAL (P&L neto % por año calendario, geo entre símbolos)

| estrategia | 00 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 | 26 | TOTAL full |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cutler_rsi3_qqq | **+64.2** | -2.2 | +9.8 | +2.2 | +6.3 | +4.8 | +2.5 | -0.4 | +22.7 | +7.3 | +12.0 | +2.7 | +4.6 | +0.2 | +3.5 | +6.5 | +5.0 | +0.4 | +0.5 | +7.5 | -2.8 | +4.6 | +9.8 | +2.5 | +3.6 | +8.7 | +4.3 | **+448** |
| rsi2_below_10 (SPY) | · | · | · | +5.8 | +1.1 | -0.3 | +4.5 | -3.2 | **0 trades** | +10.7 | +0.7 | -7.6 | +15.1 | +4.5 | +1.0 | +3.8 | +2.8 | +3.3 | -7.1 | +2.1 | +6.2 | +9.5 | -3.1 | -2.5 | +11.3 | +4.9 | -0.9 | **+80** |
| sma200_pullback_3down (all4) | +0.4 | -0.6 | -3.1 | +6.1 | +0.8 | -1.5 | +0.7 | -1.3 | +0.3 | +9.4 | +4.8 | -3.7 | +8.9 | +2.6 | +3.1 | +1.9 | +0.9 | +3.4 | -1.9 | -0.3 | +0.1 | +8.5 | +0.8 | +1.4 | +6.5 | +0.9 | +0.0 | **+61** |
| dip_3down_nofilter (SPY) | +7.8 | -3.2 | +2.5 | -1.6 | +4.3 | +1.9 | +4.7 | -0.4 | +11.2 | +15.0 | +10.0 | +2.8 | +12.6 | -0.5 | +0.7 | -2.1 | -3.6 | +2.1 | -4.8 | +1.9 | **-9.7** | +12.1 | **+17.6** | +1.4 | +4.9 | +3.6 | +3.1 | **+140** |
| willr5_qqq (lowest_close5) | +19.0 | -3.6 | **-17.6** | +26.4 | +2.4 | -10.8 | +8.4 | -3.3 | +16.5 | +22.2 | -4.3 | +8.6 | +10.0 | +8.9 | +13.7 | +9.5 | +7.3 | +11.3 | -6.8 | +14.9 | +24.3 | +22.7 | +2.5 | +10.8 | +20.6 | +19.5 | +0.8 | **+710** |
| ibs_qqq_trend_hold3 | · | -1.3 | -2.1 | +16.2 | +4.4 | -6.3 | +2.6 | -3.7 | -4.1 | +14.2 | +4.1 | +4.5 | **-9.4** | +11.8 | -2.0 | -1.6 | -1.6 | +13.0 | -2.4 | +10.9 | **+28.9** | +14.1 | -3.7 | +7.0 | **-7.1** | +7.2 | **-4.0** | **+120** |
| gapdown_1pct_above200_tp_sl (SPY) | · | · | · | · | +1.4 | · | · | -1.6 | · | +2.4 | +1.7 | **-8.5** | +1.3 | +4.3 | -3.6 | -0.6 | +1.4 | · | -1.5 | +3.4 | **-13.8** | +6.3 | -5.4 | +0.1 | -2.0 | +1.1 | +5.1 | **-10** |
| dip_2down_above200 (SPY) | · | · | -1.6 | +10.5 | -2.8 | +1.0 | +2.7 | +0.7 | **0 trades** | +10.8 | -2.8 | -8.6 | +15.9 | +8.1 | +6.2 | -2.4 | +4.4 | +4.9 | **-13.2** | +7.2 | +4.5 | **+24.3** | -0.2 | -2.2 | **+21.1** | +4.7 | -1.3 | **+128** |
| rsi2_all4_sl3_tp6 | · | -6.4 | -4.5 | +26.7 | -2.9 | +0.2 | +10.2 | +2.6 | **-6.1** | +6.2 | -1.9 | +2.1 | +6.8 | +14.1 | +0.1 | +0.9 | +2.5 | +16.2 | +1.4 | -0.4 | +7.3 | +10.6 | **-3.0** | -0.1 | **+23.8** | +8.8 | **-5.2** | **+194** |
| willr5_all4 (lowest_close5) | +2.9 | +1.0 | -8.1 | +13.4 | -0.1 | -2.4 | +7.8 | -7.4 | **+14.6** | +9.0 | -1.6 | +11.2 | +5.5 | +9.2 | +8.6 | -4.8 | +11.2 | +9.5 | **-13.5** | +9.8 | +15.5 | +17.1 | +2.5 | +0.9 | +8.4 | **+20.5** | +2.8 | **+273** |

### Concentración temporal (share de los 3 mejores años sobre el P&L acumulado en log) y prueba "sin top-3 años"

| estrategia | share top-3 años | P&L sin sus 3 mejores años | años+ / años− | veredicto concentración |
|---|---:|---:|---|---|
| cutler_rsi3_qqq | **47.8%** (2000 solo = **29%**) | +234% acumulado en trades vs +561% full → el número del leaderboard es mayormente 2000 | 24 / 3 | CONCENTRADA (un año domina) |
| rsi2_below_10 (SPY) | **59.8%** | +79.5% → **+26.5%** (-67%) | 16 / 7 | CONCENTRADA |
| sma200_pullback_3down | 54.4% | +61.0% → **+24.5%** (-60%) | 20 / 7 | CONCENTRADA (edge fino) |
| dip_3down_nofilter | 48.0% | +140% → sigue positivo | 19 / 8 | moderada |
| willr5_qqq | **31.4%** | +710% → **+320%** (sigue enorme) | 21 / 6 | DIVERSIFICADA en el tiempo |
| ibs_qqq_trend_hold3 | **68.0%** | +120% → **+28.8%** (-76%) | 13 / 13 | MUY CONCENTRADA (50% de años negativos) |
| gapdown_1pct_tp_sl | n/a | total ya es negativo (-10%) | 11 / 8 | MUERTA |
| dip_2down_above200 | **67.5%** | +128% → **+30.7%** (-76%) | 15 / 9 | MUY CONCENTRADA |
| rsi2_all4_sl3_tp6 | 60.3% | +194% → **+61.3%** (-68%) | 17 / 9 | CONCENTRADA |
| willr5_all4 | **37.1%** | positivo sin top-3 | 20 / 7 | DIVERSIFICADA en el tiempo |

### 2000–2015 vs 2016–2026 (net/trade y geo del subperíodo)

| estrategia | net/trade 00-15 | net/trade 16-26 | wr 00-15 → 16-26 | geo 00-15 / 16-26 |
|---|---:|---:|---|---|
| cutler_rsi3_qqq | **+1.704%** | +0.898% (**-47%**) | 78.2 → 77.6 | +259 / +53 |
| rsi2_below_10 (SPY) | +0.349% | +0.278% (-20%) | 74.3 → 74.2 | +40 / +28 |
| sma200_pullback_3down | +0.269% | +0.222% (-17%) | 69.5 → 68.7 | +33 / +21 |
| dip_3down_nofilter | +0.335% | +0.213% (-36%) | 69.7 → 69.2 | +86 / +29 |
| willr5_qqq | +0.283% | **+0.520%** (+84%) | 66.8 → **71.3** | +152 / **+222** |
| ibs_qqq_trend_hold3 | +0.108% | +0.291% (mejora) | 56.6 → 60.6 | +26 / +75 |
| gapdown_1pct_tp_sl | -0.081% | -0.115% (empeora) | 55.3 → 58.8 | -4 / -7 |
| dip_2down_above200 | +0.150% | +0.223% (mejora) | 69.7 → 71.7 | +41 / +62 |
| rsi2_all4_sl3_tp6 | +0.631% | +0.843% (mejora) | 48.8 → 50.5 | +65 / +78 |
| willr5_all4 | +0.179% | **+0.358%** (+100%) | 66.9 → 70.5 | +72 / +117 |

**Hallazgo:** la tesis "menos reversión post-2015" NO se verifica en agregado: 6 de 10 mejoran su edge por trade en 2016–2026. Las excepciones son Cutler (-47%), dip_3down_nofilter y gapdown (negativa en ambos regímenes).

---

## 2. RÉGIMEN DE VOLATILIDAD (vol realizada 20d del propio ETF; stress >20%)

| estrategia | NORMAL n / wr% / net/trade | STRESS n / wr% / net/trade | Δ wr |
|---|---|---|---|
| cutler_rsi3_qqq | 73 / 75.3 / +0.661% | 54 / **81.5** / **+2.383%** | +6.2 (MEJORA) |
| rsi2_below_10 (SPY) | 185 / 74.1 / +0.273% | 9 / 77.8 / +1.162% | +3.7 (n muy chico: el filtro la apaga en stress, ver §3) |
| sma200_pullback_3down | 714 / 68.3 / +0.190% | 106 / **74.5** / +0.631% | +6.2 (MEJORA) |
| dip_3down_nofilter | 253 / 70.0 / +0.192% | 78 / 67.9 / +0.591% | -2.1 |
| willr5_qqq | 360 / 69.4 / +0.265% | 257 / 67.3 / +0.526% | -2.1 (edge ABSOLUTO sube) |
| ibs_qqq_trend_hold3 | 357 / 59.4 / +0.210% | 121 / **55.4** / **+0.130%** (-38%) | -4.0 (COLAPSA) |
| gapdown_1pct_tp_sl | 79 / 59.5 / -0.071% | 10 / **40.0** / -0.337% | **-19.5** |
| dip_2down_above200 | 450 / 71.1 / +0.192% | 17 / **58.8** / **+0.009%** (-95%) | **-12.3** (COLAPSA) |
| rsi2_all4_sl3_tp6 | 554 / 50.5 / +0.719% | 112 / **44.6** / +0.768% | -5.9 (el SL contiene: media igual, wr cae) |
| willr5_all4 | 1686 / 67.9 / +0.115% | 732 / **69.3** / **+0.557%** | +1.4 (MEJORA) |

Terciles de vol (Q1 <11.8%, Q3 >17.6%) confirman el patrón: las reglas con filtro SMA200 y las sin-filtro de rango (willr5, cutler) tienen su **mayor edge absoluto en Q3**; dip_2down_above200 e IBS se aplastan en Q3 (+0.209% y +0.269% vs sus medias con wr deteriorado).

**¿Sangran las sin-stop en stress?** Sí, pero la cola vive en un puñado de trades:
- willr5_qqq (sin SL): 18/257 trades < -5% en stress; Σ del peor 5% = **-102%p**; peor trade -17.6%. En vol>35%: n=88, geo +54%, pero cola peor-10% = **-77.5%p**.
- willr5_all4 (sin SL): 51/732 trades < -5%; Σ cola peor-5% = **-324%p**; en vol>35% gana +396% acumulado pero con peores de -18%.
- dip_3down_nofilter en vol>35%: **pierde** (n=9, avg -1.00%, geo -9.8%). IBS sin SL en vol>35%: pierde (-9.7%).

---

## 3. CRISIS ESPECÍFICAS

### 2008–09 (P&L geo del año-señal)
| estrategia | 2008-09 n / wr / P&L | detalle clave |
|---|---|---|
| cutler_rsi3_qqq | 11 / 81.8 / **+31.7%** | **8/11 señales (73%) compran bajo SMA200** en pleno GFC y ganan: +9.9% nov-08 con vol65 |
| rsi2_below_10 (SPY) | 7 / 100 / +10.7% | **CERO señales en 2008**: los 39 días de RSI2<10 de 2008 estaban 100% bloqueados por el filtro SMA200 (SPY estuvo bajo su SMA200 el 98% de los días de 2008). Opera solo la recuperación de 2009 |
| sma200_pullback_3down | 34 / 82.4 / +9.5% | filtro la apaga en 2008 (+0.6%), gana en 2009 (+43%) |
| dip_3down_nofilter | 27 / 74.1 / **+27.9%** | 70% de señales bajo SMA200 y gana — la reversión sin filtro funciona EN el bear |
| willr5_qqq | 51 / 66.7 / **+42.3%** | 61% contra-tendencia, gana en los peores meses (oct-dic-08: +1.1 a +8.9 por ETF) |
| ibs_qqq_trend_hold3 | 21 / 57.1 / +9.5% | 2008 solo: **-4.1%**; el filtro SMA200 la apaga (16 días en mercado en todo 2008) |
| gapdown_1pct_tp_sl | 5 / 60 / +2.4% | casi no opera (filtro) |
| dip_2down_above200 | 15 / 73.3 / +10.8% | **cero señales en 2008** (mismo apagado del filtro); gana solo 2009 |
| rsi2_all4_sl3_tp6 | 30 / 43.3 / +2.9% | **2008: -11.8%** — sin filtro de tendencia, compra el bajista y el SL lo corta en pérdidas pequeñas pero correladas (4 SL en los 4 ETFs) |
| willr5_all4 | 189 / 68.8 / **+24.9%** | gana en los 4 símbolos; 2008: +72.5% acumulado de trades |

### Febrero–Marzo 2020 (el test del colapso real)
**TODAS las estrategias pierden en feb-mar-2020.** Sin excepción:
| estrategia | n / wr / P&L geo |
|---|---|
| cutler_rsi3_qqq | 1 / 0 / -2.8% |
| rsi2_below_10 (SPY) | 1 / 0 / **-4.6%** |
| sma200_pullback_3down | 4 / **0** / **-5.4%** — un trade perdedor en CADA uno de los 4 ETFs |
| dip_3down_nofilter | 2 / 0 / **-17.5%** (trade del 9-mar-20 con vol43: **-13.6%**, sin stop) |
| willr5_qqq | 2 / 0 / -6.6% |
| ibs_qqq_trend_hold3 | 2 / 0 / -9.6% |
| gapdown_1pct_tp_sl | 1 / 0 / **-8.6%** (TP1.5/SL-none: gap del -1% en mercado "alcista" = trampa; marzo-2020 completo: **-13.8%**) |
| dip_2down_above200 | 1 / 0 / -4.3% |
| rsi2_all4_sl3_tp6 | 4 / 25 / -1.2% (SL 3% contiene el daño) |
| willr5_all4 | 8 / **0** / **-16.7%** — las 4 señales del 6-mar-20 en los 4 ETFs, todas perdedoras: SPY -10.6%, QQQ -4.6%, DIA -12.6%, **IWM -18.1%**, abiertas hasta el 25-mar |

### 2022 completo
| estrategia | n / wr / P&L |
|---|---|
| cutler_rsi3_qqq | 7 / 85.7 / **+9.8%** (6/7 señales bajo SMA200 y ganan) |
| rsi2_below_10 (SPY) | 2 / 50 / -3.1% |
| sma200_pullback_3down | 7 / 71.4 / +0.8% |
| dip_3down_nofilter | 21 / 57.1 / **+17.6%** (90% contra-tendencia; su mejor año del siglo) |
| willr5_qqq | 28 / 60.7 / +2.5% (93% de señales bajo SMA200 — sobrevive el bear) |
| ibs_qqq_trend_hold3 | **1** / 0 / -3.7% (el filtro la apaga casi todo el año: 4 días en mercado) |
| gapdown_1pct_tp_sl | 4 / 25 / **-5.4%** |
| dip_2down_above200 | 5 / 80 / -0.2% |
| rsi2_all4_sl3_tp6 | 4 / **25** / **-3.0%** — SL en los 4 símbolos, pérdidas idénticas (-3.1/-3.1/-2.9) |
| willr5_all4 | 107 / 65.4 / +2.5% (positivo en los 4 ETFs) |

**¿Alguna regla compra sistemáticamente en el medio del bear y suma pérdidas correladas entre los 4 ETFs?** Sí, dos patrones:
1. **willr5_all4 (sin filtro ni SL)**: las señales `lowest_close_5` se disparan SIMULTÁNEAMENTE en SPY/QQQ/DIA/IWM en la misma fecha (6-mar-2020: 4 posiciones a la vez, todas perdedoras -4.6% a -18.1%; 62/88 días posicionada en marzo-20). La "diversificación all4" es **una sola posición apalancada ~x4 en el mismo evento**. Correlación mensual cross-ETF de sus retornos: **+0.48 a +0.79** (SPY-DIA 0.79, SPY-QQQ 0.69). En feb-mar y 2022 todos los símbolos pierden juntos (`<-- TODOS EN PÉRDIDA`).
2. **rsi2_all4_sl3_tp6 sin filtro de tendencia**: en bears largos (2008: -11.8%, 2022: -3.0% con wr 25%) compra debilidad contra-tendencia en los 4 ETFs y cosecha SL idénticos el mismo día — pérdidas pequeñas pero perfectamente correladas. En **enerzo-noviembre 2026 lleva -19.2%** (meses de -6 a -9% seguidos).
3. Las reglas CON filtro SMA200 no compran en el bear medio: se apagan (SPY bajo SMA200 = 98% de 2008; rsi2_below_10 tuvo **cero trades en todo 2008** con 39 setups RSI2<10 bloqueados). Su riesgo no es comprar el bajista sino perderse la cobertura y tomar los re-botes falsos de febrero-2020 (todos pierden, wr=0%).

---

## 4. CORRELACIÓN ENTRE LAS TOP-5 (¿portfolio o una sola apuesta?)

Top-5: willr5_qqq, cutler_rsi3_qqq, rsi2_below_10, dip_2down_above200, ibs_qqq_trend_hold3.

**Correlación de retornos DIARIOS mark-to-market (aproximación pedida; media off-diagonal = 0.36):**
| | willr5q | cutler | rsi2 | dip_2dn | ibs |
|---|---|---|---|---|---|
| willr5_qqq | 1.00 | 0.54 | 0.34 | 0.39 | 0.25 |
| cutler | | 1.00 | 0.30 | 0.27 | 0.12 |
| rsi2_below_10 | | | 1.00 | **0.75** | 0.27 |
| dip_2down | | | | 1.00 | 0.35 |
| ibs_qqq | | | | | 1.00 |

- **rsi2_below_10 vs dip_2down_above200: ρ=0.75 diario** — son la MISMA apuesta (89% de las señales RSI2 caen dentro de ±3 días de una señal 2-down; comparten 827/860 días en mercado).
- **willr5_qqq vs cutler: ρ=0.54**; el 52% de las señales Cutler coinciden con posiciones WilliamsR5 (misma mecánica: QQQ + salida SMA5); willr5 ∩ IBS = 326/617 señales en ±3 días.
- A nivel mensual la media baja a 0.20 y a nivel anual a ~0.4, porque las estrategias tienen exposiciones distintas (días en mercado: cutler solo 552 días en 27 años ≈ 9%/año).

**Veredicto portfolio:** no son una sola apuesta con ρ=1, pero **comparten el mismo factor (long debilidad corta en índices)** y fallan juntas en colapsos V-shape: las 5 pierden en feb-mar-2020; ≥3 de 5 pierden en 2001, 2002, 2005, 2007, 2018, 2022 y 2026. Un portfolio eq-peso diario de las top-5 rinde +461% full con DD máximo **11.3%** (agosto 2011) — la diversificación funciona en bears lentos pero NO en el crash de marzo-2020, donde todas están long al mismo tiempo.

---

## 5. DEGRADACIÓN POST-2015 DEL RSI2 CONNORS (verificación empírica)

Literatura (papers/foros citados en el dossier) reporta degradación del edge de Connors post-2015. Nuestros datos:

| variante | 2000s net/trade (t) | 2010s (t) | 2020s (t) | pre-2016 vs post-2016 | Welch t |
|---|---|---|---|---|---|
| rsi2_below_10 (SPY, SMA200, exit SMA5) | +0.364% (t=1.90) | **+0.227%** (t=1.14) | +0.386% (t=2.09) | +0.349 vs +0.278 (-20%) | +0.31 (**no significativo**) |
| cutler_rsi3_qqq (RSI corto emparentado) | **+2.115%** (t=3.91) | +0.904% (t=3.18) | +0.992% (t=1.95) | +1.704 vs +0.898 (**-47%**) | +1.58 (direccional, no significativo) |
| rsi2_all4_sl3_tp6 | +0.708% | +0.627% | **+0.891%** | +0.631 vs +0.843 (**mejora**) | — |

**Conclusión:** la degradación post-2015 del RSI2 clásico **es real pero débil en nuestros datos**: el bache es la década 2010 (+0.227%/trade, t=1.14 → estadísticamente cero) con recuperación en los 2020s; la diferencia pre/post-2016 no rechaza H0 (Welch t=0.31). Lo que SÍ muestra degradación temporal clara es el **Cutler RSI(3)** (-47% por trade post-2015) y, en términos de concentración, todas las variantes del dip familiar. El edge del RSI2 no murió: se volvió más chico y dependiente de años de pánico (2009/2012/2024 = 60% del total).

---

## HALLAZGOS → SEVERIDAD + EVIDENCIA

| # | Hallazgo | Severidad | Evidencia numérica |
|---|---|---|---|
| F1 | **gapdown_1pct_above200_tp_sl no tiene edge**: P&L total NEGATIVO (-10.3%, n=89, t=-0.47), y empeora en cada régimen (net/trade -0.06% años 2010s → **-0.21%** 2020s); marzo-2020: -13.8% | **CRÍTICA** (estrategia muerta) | tabla anual; t-stat global negativo |
| F2 | **Concentración temporal severa en 4 estrategias**: quitar los 3 mejores años borra 60–76% del P&L de rsi2_below_10 (-67%), sma200_pullback (-60%), dip_2down_above200 (-76%), ibs_qqq (-76%) | **ALTA** | §1 tabla concentración |
| F3 | **Cutler RSI3-10 QQQ: 29% del P&L total es el año 2000** (8 trades, +49.6%p de un Σlog de 170); sin 2000 su geo compuesto real (~9% exposición anual) queda en ~+5-6%/año; n=31 desde 2020 | **ALTA** | §1, detalle trades 2000 |
| F4 | **Falso portafolio all4**: señales simultáneas en los 4 ETFs el mismo día (willr5_all4: 6-mar-20 las 4 posiciones pierden -4.6/-10.6/-12.6/-18.1%; sma200_pullback feb-20 un perdedor en cada símbolo; rsi2_all4 SL idénticos en 2022). Correlación cross-ETF mensual +0.5 a +0.8 | **ALTA** (riesgo de cola x4) | §3, matriz cross-ETF |
| F5 | **Todas las estrategias sin stop sangran en el colapso real**: dip_3down_nofilter -17.5% geo y trade individual -13.6% (mar-20); willr5_all4 -16.7% con 4 posiciones simultáneas; cola de willr5: Σ peor-5%-trades en stress = **-324%p**, peores individuales -17.6/-18.1% | **ALTA** | §2, §3 feb-mar-2020 |
| F6 | **Dip-familia con filtro + sin stop colapsa el wr en stress**: dip_2down_above200 wr 71→59 y net/trade +0.19→+0.01 (n=17); IBS wr 59→55, edge -38%, pierde con vol>35 | **MEDIA-ALTA** | §2 |
| F7 | **El filtro SMA200 es un apagador en bears largos**: rsi2_below_10 y dip_2down tuvieron CERO trades en 2008 (39 setups bloqueados); IBS operó 4 días en todo 2022. El edge de estas reglas vive casi exclusivamente en correcciones dentro de bull markets | **MEDIA** (oportunidad perdida, no pérdida) | §3 2008/2022; SPY bajo SMA200 = 98% de 2008 |
| F8 | **rsi2_all4_sl3_tp6 está en drawdown severo EN VIVO**: 2026 (ene–nov) **-19.2%** con meses de -6 a -9%, y su wr cae a 25% en bears (2022) | **MEDIA-ALTA** (régimen actual adverso) | §3, detalle mensual 2026 |
| F9 | Top-5 comparten factor: ρ diario medio 0.36; par rsi2/dip_2down ρ=0.75 con 89% de señales solapadas; las 5 pierden en feb-mar-2020 | **MEDIA** (diversificación parcial real, cero en crisis) | §4 |
| F10 | La degradación post-2015 del RSI2 Connors reportada en literatura NO se confirma como cambio estructural en estos datos (Welch t=0.31); sí hay un valle en los 2010s con t≈1 (edge no detectable) | **INFORMATIVA** | §5 |

---

## VEREDICTO POR ESTRATEGIA

| estrategia | Veredicto | Fundamento |
|---|---|---|
| **willr5_qqq / willr5_all4 (lowest_close n=5, exit SMA5)** | **ROBUSTA** | positiva en 21/27 años; share top-3 solo 31–37%; edge por trade MEJORA post-2016 (+84%/+100%); wr sube en stress (all4: 69.3% y +0.56%/trade); gana en 2008, 2022 y sobrevive 2020 con pérdida acotada (-17%) | 
| **cutler_rsi3_qqq** | **CONCENTRADA EN POCOS AÑOS + DEGRADADA RECIENTE** | 29% del total en el año 2000; net/trade -47% post-2015; n=49 en 11 años; los números del leaderboard (+448%) no son replicables hacia adelante |
| **rsi2_below_10 (SPY)** | **DEGRADADA RECIENTE / CONCENTRADA** | top-3 años = 60% del P&L; valle 2010s con t=1.14; sin trades en bears (apagado por SMA200); sobrevive en 2020s pero el edge es ~+0.28%/trade sobre exposición parcial |
| **sma200_pullback_3down (all4)** | **CONCENTRADA EN POCOS AÑOS** | geo total +61% con DIA prácticamente plano (+0.5%) y 60% del P&L en 2009/2012/2021; edge por trade fino (+0.23%) que no cubre costos si se degrada |
| **dip_3down_nofilter (SPY)** | **ROBUSTA con caveat de stress extremo** | positiva en 19/27 años, gana EN los bears (2008 +11%, 2022 +18%); pero pierde en vol>35 (-9.8%) y su peor trade mar-20 es -13.6% sin stop → necesita stop o sizing |
| **dip_2down_above200 (SPY)** | **CONCENTRADA + FRÁGIL EN STRESS** | top-3 = 67.5%; wr colapsa en stress (71→59, net/trade ≈0); cero trades en 2008; ρ=0.75 con rsi2_below_10 (no aporta diversificación) |
| **willr5_qqq como bloque all4** | ver willr5: robusta PERO el empaquetado all4 multiplica x4 la cola de marzo-2020 (§F4) | — |
| **ibs_qqq_trend_hold3** | **FRÁGIL EN STRESS + CONCENTRADA** | 13 años negativos de 26; top-3 = 68%; pierde con vol>35 (-9.7%); apagada en 2022 (4 días en mercado); 2026: -4.0%; edge por trade +0.14–0.29% demasiado fino para su DD de 21.6% |
| **gapdown_1pct_above200_tp_sl** | **FRÁGIL / MUERTA** | P&L total negativo, t=-0.47, empeora década a década; -13.8% en mar-2020 y -5.4% en 2022 |
| **rsi2_all4_sl3_tp6** | **ROBUSTA en backtest largo pero FRÁGIL EN STRESS y en el régimen actual** | consistente en las 3 ventanas walk-forward del dossier (+22/+43/+21) y mejora post-2015, PERO wr cae a 25–45% en bears/stress (el SL convierte el bear en lluvia de -3%) y **2026 va -19.2%**: alerta de régimen activa |

**Conclusión ejecutiva:** la única familia con perfil genuinamente robusto es `lowest_close(5) → exit SMA5` (WilliamsR5), que además mejora en el régimen reciente; todo lo demás o depende de ≤3 años buenos, o se apaga exactamente cuando más importa (bears largos), o sangra sin stop en colapsos V. El empaquetado "all4" de cualquier regla de reversión es diversificación falsa: las señales son simultáneas y los P&L cross-ETF están correlacionados +0.5/+0.8. Portafolio top-5 eq-peso reduce DD a ~12% pero pierde en el evento que importa (marzo-2020).
