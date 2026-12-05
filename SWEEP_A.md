## Sweep de robustez de las líderes

Barrido paramétrico completo de los 3 líderes del leaderboard (Agente A). **424 configs** evaluadas en muestra completa y en el split IS/OOS con corte en 2016, con la misma convención del leaderboard: media geométrica por símbolo de `ret_net`, n agregado, win-rate ponderada por n y DD máximo entre símbolos. Criterio de elegibilidad: **n completo ≥ 100**; ranking por `net_geo` OOS.

Familias barridas: **A_dip3down** = `lower_closes` k∈{2,3,4,5} × universo {SPY, all-4} × salida `above_sma` n∈{3,5,8,10,20,50} × SL {ninguno, 2%, 3%, 5%} × filtro {ninguno, SMA200}; **B_rsi2** = `rsi_dip` n=2 level∈{5,10,15,20} en los 4 ETFs con salida `above_sma` n∈{3,5,8} o `tp_sl` TP∈{4,6}% × SL∈{2,3}%; **C_dip3_tp_sl** = k=3 (SPY) con TP∈{3,4,5,6}% × SL∈{1.5,2,3}%.

Se evalúan las variantes tal como están declaradas en el catálogo; para los setups `tp_sl` el motor no aplica límite de días (el campo `max_hold_days` del catálogo no está implementado en la rama `tp_sl`), así que esas configs quedan con TP/SL y posición abierta si ninguno se toca: es exactamente lo que hace la versión líder del leaderboard, así que la comparación entre familias es coherente.

### Top-15 configs por retorno neto OOS (2016→2026)

`Rob%` = % del vecindario paramétrico (configs a distancia ≤2 en el grid, con n≥100) cuyo OOS conserva al menos el 75% del valor mostrado. `Rel` = mediana del vecindario dividida por el valor mostrado: ~1 es meseta plana, ≪1 es pico aislado.

| # | Familia | Parámetros | n full | Full net_geo % | DD full % | OOS net_geo % | OOS n | IS net_geo % | Rob% | Rel |
|---|---------|------------|-------:|---------------:|----------:|--------------:|------:|-------------:|-----:|----:|
| 1 | C_dip3_tp_sl | sl=3, tp=5 | 163 | +263.8 | 15.8 | +147.5 | 77 | +44.4 | 26.6 | 0.56 |
| 2 | C_dip3_tp_sl | sl=3, tp=6 | 126 | +289.5 | 17.2 | +129.7 | 61 | +67.7 | 41.6 | 0.54 |
| 3 | B_rsi2 | exit=tp_sl, level=20, sl=3, tp=6 | 623 | +247.2 | 23.1 | +110.4 | 289 | +66.6 | 25.0 | 0.69 |
| 4 | B_rsi2 | exit=tp_sl, level=15, sl=3, tp=6 | 552 | +211.9 | 25.1 | +104.7 | 253 | +61.2 | 23.6 | 0.66 |
| 5 | A_dip3down | exit=sma50, filt=none, k=3, sl=none, uni=SPY | 591 | +163.9 | 31.8 | +96.6 | 251 | +41.1 | 18.2 | 0.48 |
| 6 | A_dip3down | exit=sma5, filt=none, k=3, sl=none, uni=SPY | 647 | +215.3 | 28.8 | +90.3 | 263 | +82.9 | 11.0 | 0.48 |
| 7 | C_dip3_tp_sl | sl=3, tp=4 | 186 | +165.7 | 16.8 | +89.5 | 86 | +40.4 | 53.4 | 0.75 |
| 8 | A_dip3down | exit=sma20, filt=none, k=3, sl=none, uni=SPY | 586 | +159.5 | 37.6 | +82.5 | 242 | +45.3 | 0.0 | 0.43 |
| 9 | B_rsi2 | exit=tp_sl, level=5, sl=3, tp=6 | 302 | +126.8 | 21.6 | +81.5 | 147 | +32.0 | 0.0 | 0.65 |
| 10 | A_dip3down | exit=sma5, filt=none, k=2, sl=none, uni=all4 | 4636 | +179.0 | 38.5 | +80.5 | 1895 | +63.5 | 2.5 | 0.37 |
| 11 | B_rsi2 | exit=tp_sl, level=20, sl=3, tp=4 | 804 | +147.4 | 23.1 | +80.5 | 359 | +38.1 | 66.7 | 0.86 |
| 12 | A_dip3down | exit=sma8, filt=none, k=2, sl=none, uni=all4 | 4463 | +164.3 | 43.0 | +80.4 | 1835 | +54.2 | 3.4 | 0.41 |
| 13 | C_dip3_tp_sl | sl=2, tp=4 | 245 | +124.1 | 18.4 | +77.0 | 116 | +20.3 | 50.0 | 0.77 |
| 14 | B_rsi2 | exit=tp_sl, level=15, sl=2, tp=6 | 689 | +118.5 | 35.4 | +76.1 | 304 | +30.9 | 47.2 | 0.71 |
| 15 | A_dip3down | exit=sma8, filt=none, k=3, sl=none, uni=SPY | 617 | +359.7 | 30.8 | +75.1 | 247 | +171.9 | 29.1 | 0.52 |

### Veredicto meseta vs pico aislado, por familia

- **A_dip3down** — grid de 384 configs con OOS medible. OOS: mediana **+3.7%**, peor `exit=sma10, filt=none, k=2, sl=2, uni=SPY` = -43.6%, mejor `exit=sma50, filt=none, k=3, sl=none, uni=SPY` = **+96.6%**.
  - Vecindario del mejor: vecinos directos que conservan ≥75% de su OOS → **28.6%** (n=7, mediana vecina 45.2%); a distancia ≤2 parámetros → **7.7%** (n=26). Score absoluto **18.2**, forma local **rel=0.48** → **PICO MODERADO**.
  - Meseta de la familia (el vecindario más alto y estable del grid): `exit=sma50, filt=none, k=3, sl=none, uni=SPY` → OOS +96.6%, mediana vecina **45.2%**, score 18.2 (full +163.9%, DD 31.8%).
- **B_rsi2** — grid de 28 configs con OOS medible. OOS: mediana **+41.4%**, peor `exit=sma8, level=5, sl=none, tp=-` = +13.9%, mejor `exit=tp_sl, level=20, sl=3, tp=6` = **+110.4%**.
  - Vecindario del mejor: vecinos directos que conservan ≥75% de su OOS → **33.3%** (n=3, mediana vecina 72.8%); a distancia ≤2 parámetros → **16.7%** (n=6). Score absoluto **25.0**, forma local **rel=0.69** → **LADERA SUAVE (pico dentro de region rentable)**.
  - Meseta de la familia (el vecindario más alto y estable del grid): `exit=tp_sl, level=20, sl=2, tp=6` → OOS +64.3%, mediana vecina **78.3%**, score 91.7 (full +101.9%, DD 35.8%).
- **C_dip3_tp_sl** — grid de 12 configs con OOS medible. OOS: mediana **+69.5%**, peor `sl=2, tp=3` = +29.4%, mejor `sl=3, tp=5` = **+147.5%**.
  - Vecindario del mejor: vecinos directos que conservan ≥75% de su OOS → **33.3%** (n=3, mediana vecina 77.0%); a distancia ≤2 parámetros → **20.0%** (n=5). Score absoluto **26.6**, forma local **rel=0.56** → **LADERA SUAVE (pico dentro de region rentable)**.
  - Meseta de la familia (el vecindario más alto y estable del grid): `sl=3, tp=5` → OOS +147.5%, mediana vecina **77.0%**, score 26.6 (full +263.8%, DD 15.8%).

### Marginales OOS por dimensión (mediana / min / max de la dimensión; solo configs con n≥100)

**A_dip3down**

- `k` → 2: +4.2 (-43.6…+80.5, c=96) · 3: +5.2 (-31.2…+96.6, c=96) · 4: +7.6 (-16.6…+57.6, c=96) · 5: +1.6 (-27.3…+51.7, c=72)
- `uni` → SPY: +8.3 (-43.6…+96.6, c=168) · all4: +1.8 (-31.2…+80.5, c=192)
- `exit` → sma10: -5.0 (-43.6…+41.2, c=60) · sma20: +8.6 (-26.0…+82.5, c=60) · sma3: +1.0 (-34.3…+55.8, c=60) · sma5: +10.0 (-30.1…+90.3, c=60) · sma50: +14.0 (-30.0…+96.6, c=60) · sma8: +6.4 (-36.0…+80.4, c=60)
- `sl` → 2: -9.9 (-43.6…+31.2, c=90) · 3: +0.2 (-27.5…+60.5, c=90) · 5: +10.3 (-16.6…+61.0, c=90) · none: +26.4 (-8.4…+96.6, c=90)
- `filt` → none: +10.0 (-43.6…+96.6, c=192) · sma200: +1.4 (-30.0…+59.9, c=168)

**B_rsi2**

- `level` → 10: +40.6 (+18.6…+54.4, c=7) · 15: +41.0 (+22.7…+104.7, c=7) · 20: +49.0 (+29.4…+110.4, c=7) · 5: +34.9 (+13.9…+81.5, c=7)
- `exit` → sma3: +21.3 (+18.6…+29.4, c=4) · sma5: +28.5 (+18.2…+40.4, c=4) · sma8: +33.1 (+13.9…+48.7, c=4) · tp_sl: +54.0 (+34.9…+110.4, c=16)
- `tp` → -: +25.6 (+13.9…+48.7, c=12) · 4: +45.4 (+34.9…+80.5, c=8) · 6: +70.2 (+52.2…+110.4, c=8)
- `sl` → 2: +50.6 (+34.9…+76.1, c=8) · 3: +75.0 (+40.6…+110.4, c=8) · none: +25.6 (+13.9…+48.7, c=12)

**C_dip3_tp_sl**

- `tp` → 3: +31.1 (+29.4…+57.2, c=3) · 4: +77.0 (+69.1…+89.5, c=3) · 5: +61.6 (+54.9…+147.5, c=3) · 6: +74.7 (+70.0…+129.7, c=3)
- `sl` → 1.5: +65.3 (+31.1…+74.7, c=4) · 2: +62.5 (+29.4…+77.0, c=4) · 3: +109.6 (+57.2…+147.5, c=4)

### Meseta a nivel de región (todas las configs dentro de una zona del grid)

Esta es la prueba más honesta de meseta: si TODAS las combinaciones de una región son rentables en OOS, el resultado no depende de un punto paramétrico.

| Familia | Región | configs | % positivas OOS | OOS mediana | OOS min | OOS max | DD máx OOS % |
|---------|--------|--------:|----------------:|------------:|--------:|--------:|-------------:|
| A_dip3down | k∈{2,3} · sl=None · filt=none | 24 | 100% | +48.5% | +6.5% | +96.6% | 43.4 |
| A_dip3down | cualquier k · sl=None · filt=sma200 | 48 | 90% | +14.7% | -18.9% | +59.9% | 45.1 |
| A_dip3down | k∈{4,5} · sl=None · filt=none | 24 | 92% | +19.9% | -4.0% | +57.6% | 40.8 |
| A_dip3down | cualquier k · sl=pct(2-5%) | 288 | 47% | -1.9% | -43.6% | +61.0% | 62.8 |
| B_rsi2 | tp_sl con SL 3% | 8 | 100% | +75.0% | +40.6% | +110.4% | 22.2 |
| B_rsi2 | tp_sl con SL 2% | 8 | 100% | +50.6% | +34.9% | +76.1% | 35.8 |
| B_rsi2 | above_sma sin SL | 12 | 100% | +25.6% | +13.9% | +48.7% | 40.1 |
| C_dip3_tp_sl | SL 3% · TP≥4% | 3 | 100% | +129.7% | +89.5% | +147.5% | 17.2 |
| C_dip3_tp_sl | TP=3% (cualquier SL) | 3 | 100% | +31.1% | +29.4% | +57.2% | 19.4 |

### Conclusiones

- **La meseta real de A (dip_3down) es la región `k∈{2,3} · sin stop loss · sin filtro`**: 24 configs y el 100% cierra con OOS positivo (mediana **+48.5%**, mínimo +6.5%). El valor exacto de `k` y del SMA de salida casi no importa; lo que sí importa es NO poner stop: con SL porcentual solo el 47% sigue positivo y la mediana cae a **-1.9%** (peor caso −43.6%). El stop de 2-5% corta los rebotes que generan el edge: es un destructor de rentabilidad, no un estabilizador.
- **El filtro SMA200 empeora a las líderes en OOS**, al revés de lo que pregonan los gurús: sin filtro mediana **+38.9%** vs con SMA200 **+14.7%**. En 2016-2026 el filtro saca del mercado exactamente en los rebotes que la estrategia monetiza, y reduce el número de trades. La versión 'limpia' de catálogo (con filtro) es la región menos robusta del grid A.
- **El líder puntual de A (`exit=sma50`) es un pico dentro de una ladera**: su propio vecindario a distancia ≤2 solo mantiene el 7.7% al 75% de su nivel (rel=0.48). Elegirlo por ser el máximo del ranking sería sobreajustar: dentro de la meseta `k∈{2,3} · sl=None · filt=none` las medianas OOS por salida son sma10 +39, sma20 +54, sma3 +36, sma5 +65, sma50 +44, sma8 +67, así que el SMA de salida importa poco y sma5/sma8 son opciones igual de buenas con menos varianza.
- **B_rsi2 es la familia más robusta y su edge está en TP/SL, no en el nivel de RSI.** Con `tp_sl` y SL 3% (8 configs) el 100% cierra positivo (mediana **+75.0%**, rango +40.6…+110.4%) y level∈{5,10,15,20} apenas cambia el resultado (+35% a +49%). Con salida por SMA corta sin SL la mediana baja a +25.6%. TP 6% domina a TP 4% de forma consistente en todo el grid: es una meseta ancha, no un pico.
- **C_dip3_tp_sl tiene los números más altos pero la muestra más fina y el ajuste más frágil**: solo n OOS de 61-102 trades, y mover un paso el TP (5→4) derrumba el mejor resultado de +147.5% a +89.5%. Aun así toda la familia es positiva (mediana +69.5%, mínimo +29.4%) y la dirección robusta es SL 3% con TP ≥4%; TP=3% es sistemáticamente lo peor (+29…+57%).
- **Regla práctica para el leaderboard**: rankear por mediana del vecindario OOS, no por el valor puntual. Las dos cifras más altas del sweep (C TP5/SL3 y C TP6/SL3) son las que menos trades tienen (77 y 61 en OOS). Las configs que combinan nivel alto con vecindario estable son `exit=tp_sl, level=20, sl=3, tp=6` (OOS +110.4%, mediana vecina 72.8%, n OOS=289) y `dip_3down k∈{2,3} sin filtro ni SL` (mediana +48% OOS en las 24 configs con ≥200 trades fuera de muestra).
