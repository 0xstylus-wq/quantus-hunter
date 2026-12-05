# Barrido final RSI(2)+tp_sl — Agente F

## Metodología

- Grid completo: level {10,15,20} × TP {4,6,8} × SL {pct 2/3/4, atr14×1.5} × max_hold_days {10,20,30,None} × universo {all4 = SPY+QQQ+DIA+IWM, spyqqq = SPY+QQQ}. **288 configs** (la especificación decía ~216; 3·3·4·4·2 = 288).
- Comisión realista **0.001/lado**. Motor local reimplementando el loop de `run_strategy` (verificado idéntico al engine: baseline da n=1264, net_geo +166.75%, dd 52.7% en ambos).
- Cada config evaluada en: FULL (2000-2026), IS (<2016), OOS (≥2016) y las 3 ventanas de test walk-forward del Agente E, cortando filas por año: **W1 2011-2015, W2 2016-2020, W3 2021-2026**.
- Métrica: `net_geo` = media geométrica de ret_net entre símbolos; DD = máximo drawdown por símbolo (peor); ranking por **mínimo net_geo entre las 3 ventanas** (criterio peor-ventana). Filtro: n_full ≥ 300 y net_geo > 0 en W1/W2/W3. Eligibles: 279/288 — la familia es enorme y casi toda positiva en las 3 ventanas; el ranking separa por robustez, no por supervivencia.
- Nota anti-overfitting: los niveles top de worst-window están dominados por spyqqq (menos trades = más varianza). La recomendación final pondera también el tamaño muestral y la meseta vecina.

## Top 15 por peor ventana (comisión 0.001/lado)

| # | lvl | tp | sl | hold | univ | n_full | full% | ddF% | OOS% | W1% | W2% | W3% | **worst%** |
|--:|--:|--:|----|-----:|------|-----:|------:|-----:|-----:|----:|----:|----:|-----:|
| 1 | 20 | 8 | pct4 | 20 | spyqqq | 674 | +431.1 | 39.7 | +158.8 | +50.2 | +56.5 | +56.9 | **+50.2** |
| 2 | 15 | 8 | pct4 | — | spyqqq | 417 | +401.8 | 53.7 | +179.7 | +50.2 | +60.4 | +63.7 | **+50.2** |
| 3 | 15 | 6 | pct4 | — | spyqqq | 503 | +333.9 | 58.8 | +182.2 | +65.1 | +50.0 | +80.1 | **+50.0** |
| 4 | 20 | 6 | pct2 | 20 | spyqqq | 937 | +133.2 | 60.8 | +160.7 | +52.0 | +69.0 | +49.8 | **+49.8** |
| 5 | 20 | 8 | pct4 | — | all4 | 888 | +535.8 | 47.9 | +177.7 | +49.7 | +66.5 | +52.5 | **+49.7** |
| 6 | 20 | 6 | pct4 | 20 | spyqqq | 715 | +426.8 | 41.9 | +148.9 | +75.4 | +47.7 | +59.1 | **+47.7** |
| 7 | 15 | 6 | pct3 | — | spyqqq | 594 | +173.7 | 53.5 | +166.3 | +46.0 | +49.4 | +71.4 | **+46.0** |
| 8 | 15 | 8 | pct3 | 30 | all4 | 1183 | +266.8 | 58.8 | +137.9 | +54.8 | +45.4 | +56.5 | **+45.4** |
| 9 | 20 | 6 | pct4 | — | spyqqq | 568 | +426.7 | 50.0 | +158.1 | +56.5 | +68.5 | +45.3 | **+45.3** |
| 10 | 15 | 6 | pct2 | — | spyqqq | 714 | +79.9 | 56.0 | +115.5 | +44.8 | +44.5 | +47.3 | **+44.5** |
| 11 | 15 | 8 | pct4 | — | all4 | 801 | +413.1 | 53.7 | +141.0 | +52.6 | +43.6 | +57.4 | **+43.6** |
| 12 | 20 | 8 | atr14×1.5 | — | spyqqq | 585 | +502.2 | 62.6 | +231.2 | +43.5 | +70.9 | +77.9 | **+43.5** |
| 13 | 15 | 6 | pct3 | — | all4 | 1132 | +193.2 | 53.5 | +137.4 | +43.3 | +48.1 | +51.4 | **+43.3** |
| 14 | 20 | 8 | atr14×1.5 | 30 | all4 | 1372 | +358.2 | 62.6 | +160.2 | +42.1 | +55.6 | +50.7 | **+42.1** |
| 15 | 20 | 8 | pct4 | — | spyqqq | 469 | +577.3 | 47.9 | +254.0 | +41.6 | +94.8 | +66.4 | **+41.6** |

Lecturas del grid:
- **SL pct4 y hold sin límite o largo dominan**: soltar el max_hold (dejar que TP/SL cierren) sube el worst-window casi siempre; la baseline hold=30 corta ganadores. SL 2% es demasiado ceñido (full bajo), atr14×1.5 funciona pero con los DD más altos.
- **spyqqq mejora el worst-window** pero con n por ventana ~100-230: más varianza de selección. En all4, `lvl15 tp8 pct3 hold30` (n=1183) y `lvl15 tp6 pct3 holdNone` (n=1132) son las opciones robustas con muestra grande.
- La baseline E (`lvl15 tp6 pct3 hold30`, all4) queda en worst **+37.9%** — el grid la mejora sin esfuerzo: soltar el hold o subir TP a 8 la sube a +43/+45% con n>1100.

## Rédución de DD (cartera 1/K + SL escalado por vol)

DD reportados como "ddF" son **por símbolo** y están inflados: el motor apila todo el capital en cada símbolo. Simulando una cartera real que reparte el capital a partes iguales entre los K símbolos del universo, el DD compuesto cae brutalmente (SPY/QQQ/DIA correlacionan pero sus trades RSI(2) no son simultáneos):

| config | ddF por símbolo | **DD cartera** | full ret cartera | worst W |
|---|--:|--:|--:|--:|
| lvl20 tp8 pct4 hold20 [spyqqq] | 39.7 | **24.2** | +431% | +50.2 |
| lvl15 tp6 pct4 holdNone [spyqqq] | 58.8 | **19.2** | +335% | +50.0 |
| lvl20 tp6 pct4 hold20 [spyqqq] | 41.9 | **19.7** | +431% | +47.7 |
| lvl15 tp8 pct3 hold30 [all4] | 58.8 | **18.0** | +283% | +45.4 |

SL escalado por volatilidad (pct × clamp(vol14/2.5%, 0.6, 1.8)): **no ayuda de forma estable** — worst-window sube en 5/7 configs con SL pct y baja solo donde el pct fijo era ceñido (pct2: +49.8→+48.0). Veredicto: quedarse con SL pct fijo; la diversificación de cartera es lo que resuelve el DD, no el stop adaptativo.

## Paso 3 — puerta de régimen (vol14 > mediana60 y < 40% ann.) sobre top-5

| config | n full | geo full ung→gate | ddF ung→gate | OOS ung→gate | **worst W ung→gate** |
|---|--:|---|---|---|---|
| lvl20 tp8 pct4 hold20 [spyqqq] | 674→369 | +431 → +316 | 39.7 → 26.5 | +159 → +85 | +50.2 → **+27.7** ✗ |
| lvl15 tp8 pct4 holdNone [spyqqq] | 417→244 | +402 → +250 | 53.7 → 29.8 | +180 → +76 | +50.2 → **+25.2** ✗ |
| lvl15 tp6 pct4 holdNone [spyqqq] | 503→292 | +334 → +242 | 58.8 → 34.3 | +182 → +49 | +50.0 → **+21.2** ✗ |
| lvl20 tp6 pct2 hold20 [spyqqq] | 937→498 | +133 → +48 | 60.8 → 31.9 | +161 → +32 | +49.8 → **+2.1** ✗✗ |
| lvl20 tp8 pct4 holdNone [all4] | 888→539 | +536 → +252 | 47.9 → 37.6 | +178 → +65 | +49.7 → **+26.1** ✗ |

**Veredicto de la puerta: RECHAZADA en las 5/5 configs.** Reduce DD (~-10 a -14 pts) pero destruye el worst-window (mitad o peor). La tesis "panic dip = mejor edge" no se sostiene: los dips RSI(2) en volatilidad BAJA son igual o más rentables, y la puerta elimina ~45% de los trades — incluidos los mejores. El control de riesgo ya está dentro del sistema (SL 3-4% por trade + cartera diversificada); el gate solo quita muestra sin añadir alfa.

## Recomendación final

Criterio peor-ventana con comisión realista 0.001/lado, priorizando también n grande y meseta vecina:

**Núcleo (elegir uno o combinar): `lvl15 tp8 pct3 hold30 [all4]`**
- FULL: n=1183, net_geo **+266.8%**, DD cartera 18.0% | IS +56.8% | OOS +137.9%
- W1/W2/W3 = **+54.8 / +45.4 / +56.5%** → worst **+45.4%** (vs baseline E: +37.9%)

**Alternativa de muestra máxima: `lvl15 tp6 pct3 holdNone [all4]`**
- FULL: n=1132, net_geo +193.2%, DD cartera ~19% | OOS +137.4%
- W = +43.3 / +48.1 / **+51.4** → worst +43.3; es la más plana entre ventanas (ventanas casi idénticas = máxima estabilidad) y solo cambia 1 parámetro respecto del winner walk-forward honesto de E (hold 30→∞).

**Alto riesgo/retorno si se acepta menos muestra: `lvl20 tp8 pct4 hold20 [SPY+QQQ]`** — worst +50.2%, full +431%, DD cartera 24.2%, pero n=674 y universo estrecho: más expuesto a varianza de selección.

Lo que **NO** supera (explícito):
- **No bate Buy & Hold en ninguna ventana**: B&H geo = +76.8% (W1), +119.8% (W2), +92.6% (W3); los mejores configs dan +45 a +57% por ventana. A full-sample tampoco: B&H desde 2005 ≈ **+698%** vs +267% del núcleo. El edge es real, consistente y sobrevive costes — pero es un sistema de retorno absoluto moderado con DD controlado (~18-24%), no un sustituto del buy-and-hold en un bull secular.
- No mejora aplicándole overlays de régimen (puerta vol: rechazada) ni stops adaptativos por volatilidad (peor que pct fijo).

Artefactos: `sweep_f.py`, `cache/sweep_f.json` (288 resultados completos + top15 + gate_comparison + dd_reduction). Ningún archivo existente fue modificado.
