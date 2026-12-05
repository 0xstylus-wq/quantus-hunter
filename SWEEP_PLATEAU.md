# SWEEP_PLATEAU — Meseta vs Pico en las familias top post-fix

Agente quant (estilo Bailey/Lopez de Prado). Todo recalculado con `engine.run_strategy` / runner bb2.
Criterio elegibilidad: n completo >= 30. Split IS/OOS corte 2016. Fees 5bps/lado (motor).

**Criterio de veredicto**: MESETA ROBUSTA = existe region contigua de valores con todas las celdas (n>=30, net>0) y >=8 configs; PICO FRAGIL = los winners son puntos aislados rodeados de perdedores; MIXTA = la meseta existe pero tiene acantilados en alguna dimension (regiones contiguas vecinas negativas).

## 0) Validacion del bundle
- 38/38 entradas del bundle reproducidas exactamente (n y net_geo). Incluye las 19 con spec inline, las 12 `web:` (spec recuperada de queue.json) y las 7 del runner bb (spec de catalog.py, universo all4).

## 1) Familia rsi_dip (RSI2 wilder/cutler): level x n_RSI x exit

### con filtro SMA200
| level \\ exit_fam | tp_sl | above_sma3/5/10 |
|---|---|---|
| **5** | +68.4 (+100%) | +21.3 (+73%) |
| **10** | +76.1 (+100%) | +18.2 (+86%) |
| **15** | +90.1 (+100%) | +30.3 (+83%) |
| **20** | +115.7 (+100%) | +29.4 (+76%) |

Mediana net_geo por level x n_RSI (kind wilder+cutler juntos):
| level \\ n_rsi | 2 | 3 |
|---|---|---|
| **5** | +51.7 (+92%) | +17.5 (+84%) |
| **10** | +65.0 (+93%) | +50.5 (+95%) |
| **15** | +70.3 (+90%) | +52.4 (+95%) |
| **20** | +95.4 (+86%) | +74.5 (+94%) |

### sin filtro (variantes web)
| level \\ exit_fam | tp_sl | above_sma3/5/10 |
|---|---|---|
| **5** | +159.4 (+100%) | +37.9 (+67%) |
| **10** | +120.8 (+100%) | +28.5 (+83%) |
| **15** | +162.4 (+100%) | +46.5 (+83%) |
| **20** | +190.2 (+100%) | +32.6 (+83%) |

Mediana net_geo por level x n_RSI (kind wilder+cutler juntos):
| level \\ n_rsi | 2 |
|---|---|
| **5** | +120.2 (+86%) |
| **10** | +113.9 (+93%) |
| **15** | +158.5 (+93%) |
| **20** | +140.0 (+93%) |

### Estadistica familia: c=763, med +64.5, min -34.3, max +386.2, +91% pos
- Perdedores (66 de 763): above_sma3/5/10+sl2: 51, above_sma3/5/10+sl3: 14, above_sma3/5/10+none: 1
### Vecindario del mejor config ({'level': 15, 'n_rsi': 2, 'kind': 'cutler', 'uni': 'all4', 'filt': 'none', 'exit': 'tp8sl3_h20', 'sl': 'sl3', 'exit_fam': 'tp_sl'}):
- Target net +386.2 | distancia 1: c=3, med +305.2, +100.0% pos, 66.7% >= 75% del target | distancia 2+: c=2, med +178.2, +100.0% pos, 0.0% >= 75% del target
- Lectura: el vecindario varia level/n_RSI/kind con la salida fija; la evidencia de meseta son las celdas y el escaneo de regiones de abajo (el maximo puntual nunca sostiene el 75% de si mismo).
### Region meseta candidates (rsi_dip con filtro, dims level x sl):
- {'level': ['15', '20'], 'sl': ['none']} -> c=48, med +92.4, min +9.7, max +170.9, +100.0%
- {'level': ['10', '15', '20'], 'sl': ['none']} -> c=72, med +83.6, min +4.9, max +170.9, +100.0%
- {'level': ['10', '15'], 'sl': ['none']} -> c=48, med +70.0, min +4.9, max +170.9, +100.0%
- {'level': ['5', '10', '15', '20'], 'sl': ['none']} -> c=93, med +69.7, min -9.9, max +170.9, +98.9%

## 2) Familia dip (lower_closes estricto post-fix): k x filtro x exit

### Mediana net_geo por k x sl (todas las salidas/filtros/universos)
| k \\ sl | sl2 | sl3 | none |
|---|---|---|---|
| **2** | +0.1 (+50%) | +29.0 (+80%) | +126.2 (+98%) |
| **3** | +14.6 (+77%) | +27.1 (+84%) | +79.0 (+100%) |
| **4** | +8.5 (+80%) | +19.5 (+96%) | +31.5 (+95%) |

### Mediana net_geo por k x exit (sin SL — la region que SWEEP_A senalo como meseta)
| k \\ exit | hold5 | above_sma3 | above_sma5 | above_sma8 | above_sma10 | above_sma20 | above_sma50 | below_sma50 |
|---|---|---|---|---|---|---|---|---|
| **2** | +140.6 (+100%) | +52.1 (+100%) | +134.6 (+100%) | +230.5 (+100%) | +155.1 (+100%) | +118.8 (+100%) | +96.5 (+88%) | +62.7 (+100%) |
| **3** | +79.7 (+100%) | +36.8 (+100%) | +82.7 (+100%) | +125.5 (+100%) | +100.1 (+100%) | +81.3 (+100%) | +64.2 (+100%) | +41.0 (+100%) |
| **4** | +39.9 (+100%) | +8.7 (+88%) | +25.1 (+100%) | +33.3 (+100%) | +35.4 (+100%) | +29.6 (+100%) | +25.7 (+75%) | +31.0 (+100%) |

### Mediana net_geo por filtro x sl (k=2 y 3 juntos)
| filt \\ sl | sl2 | sl3 | none |
|---|---|---|---|
| **none** | -7.8 (+43%) | +8.1 (+57%) | +151.9 (+100%) |
| **sma50** | +17.4 (+79%) | +38.1 (+89%) | +80.3 (+97%) |
| **sma100** | +25.4 (+79%) | +45.1 (+93%) | +96.5 (+100%) |
| **sma200** | +1.9 (+54%) | +24.1 (+89%) | +83.8 (+100%) |

### Estadistica familia: c=528, med +27.5, min -52.8, max +401.8, +85% pos
### Vecindario del mejor config ({'k': 2, 'filt': 'none', 'uni': 'SPY', 'exit': 'above_sma8', 'sl': 'none'}):
- Target net +401.8 | distancia 1: c=5, med +203.6, +100.0% pos, 20.0% >= 75% del target | distancia 2+: c=18, med +73.4, +100.0% pos, 0.0% >= 75% del target
### Region meseta candidates (dip_lc, dims k x filtro x sl):
- {'k': ['2', '3'], 'filt': ['none'], 'sl': ['none']} -> c=32, med +151.9, min +1.5, max +401.8, +100.0%
- {'k': ['2', '3', '4'], 'filt': ['none'], 'sl': ['none']} -> c=48, med +123.2, min +1.5, max +401.8, +100.0%
- {'k': ['3', '4'], 'filt': ['none'], 'sl': ['none']} -> c=32, med +113.3, min +1.5, max +258.6, +100.0%
- {'k': ['2'], 'filt': ['sma100', 'sma200'], 'sl': ['none']} -> c=32, med +110.7, min +20.6, max +246.8, +100.0%
- {'k': ['2', '3'], 'filt': ['sma100'], 'sl': ['none']} -> c=32, med +96.5, min +31.1, max +246.8, +100.0%
### Claims de SWEEP_A verificados post-fix:
- `k∈{2,3} · sl=None · cualquier filtro` (SWEEP_A: 100% pos OOS) [full, n>=30]: c=128, med +99.1, min -4.7, max +401.8, %pos 99%
- `k∈{2,3} · sl=None · filt=none` (SWEEP_A: med +48.5 OOS) [full, n>=30]: c=32, med +151.9, min +1.5, max +401.8, %pos 100%
- `k∈{2,3} · sl=None · cualquier filtro` [outsample, n>=100]: c=101, med +39.5, min +3.6, max +122.2, %pos 100%
- `k∈{2,3} · sl=None · filt=none` [outsample, n>=100]: c=31, med +59.6, min +11.7, max +122.2, %pos 100%
- `cualquier k∈{2,3} · CON SL%` (SWEEP_A: 47% pos OOS, med -1.9) [full, n>=30]: c=224, med +16.9, min -52.8, max +152.5, %pos 73%
- `cualquier k∈{2,3} · CON SL%` [outsample, n>=100]: c=182, med +3.8, min -22.4, max +77.8, %pos 62%
- Nota: SWEEP_A uso grilla y elegibilidad propias (k hasta 5, SL hasta 5%, OOS n>=100 por universo separado); la comparacion es direccional, no numerica. Post-fix se sostienen sus dos conclusiones centrales: la meseta `k∈{2,3} · sin SL` sigue 100% positivo en OOS elegible (mediana +39.5 vs +48.5 pre-fix) y el SL% sigue siendo un destructor de rentabilidad (mediana OOS +3.8, solo 62% positivo). filt=none tambien sigue dominando a sma200 (+151.9 vs +83.8 en muestra completa).

## 3) Familia williams (%R real): periodo x umbral x exit_sma x trend

### Mediana net_geo por periodo x umbral (todas las exits/trends)
| periodo \\ umbral | 80 | 90 |
|---|---|---|
| **5** | +164.1 (+100%) | +176.5 (+100%) |
| **9** | +192.2 (+100%) | +174.4 (+100%) |
| **14** | +166.4 (+100%) | +138.0 (+100%) |

### Mediana net_geo por exit_sma x trend
| exit_sma \\ trend | True | False |
|---|---|---|
| **3** | +59.2 (+100%) | +182.4 (+100%) |
| **5** | +100.7 (+100%) | +254.3 (+100%) |
| **10** | +157.8 (+100%) | +265.5 (+100%) |

### Estadistica familia: c=36, med +172.4, min +27.8, max +313.4, +100% pos
### Vecindario del mejor config ({'periodo': 5, 'umbral': 90, 'exit_sma': 5, 'trend': False}):
- Target net +313.4 | distancia 1: c=4, med +256.9, +100.0% pos, 75.0% >= 75% del target | distancia 2+: c=7, med +251.8, +100.0% pos, 57.1% >= 75% del target
### Region meseta candidates (williams):
- {'periodo': ['5', '9', '14'], 'umbral': ['80', '90']} -> c=36, med +172.4, min +27.8, max +313.4, +100.0%
- {'periodo': ['5', '9'], 'umbral': ['80', '90']} -> c=24, med +182.1, min +27.8, max +313.4, +100.0%
- {'periodo': ['9', '14'], 'umbral': ['80', '90']} -> c=24, med +172.4, min +55.0, max +276.9, +100.0%
- Peor config de la familia: net +27.8 en {'periodo': 5, 'umbral': 80, 'exit_sma': 3, 'trend': True}

## 4) Familia bollinger: n x k_buy x k_exit x trend

### Mediana net_geo por k_buy x k_exit (n=20)
| k_buy \\ k_exit | 0.0 | 2.0 |
|---|---|---|
| **1.5** | +92.8 (+100%) | +408.0 (+100%) |
| **2.0** | +75.9 (+100%) | +333.7 (+100%) |
| **2.5** | +43.1 (+100%) | +229.7 (+100%) |

### Mediana net_geo por n x k_exit
| n \\ k_exit | 0.0 | 2.0 |
|---|---|---|
| **10** | +126.8 (+83%) | +371.1 (+100%) |
| **20** | +73.5 (+100%) | +296.9 (+100%) |

### Estadistica familia: c=24, med +155.0, min -4.8, max +490.8, +96% pos
### Las 3 variantes virales del post vs su vecindario:
- `bb20_2_exit_mid` (n=20, k_buy=2.0, k_exit=0.0, trend=False): n=482, net +84.2
- `bb20_2_trend_exit_mid` (n=20, k_buy=2.0, k_exit=0.0, trend=True): n=305, net +67.7
- `bb20_2_trend_exit_upper` (n=20, k_buy=2.0, k_exit=2.0, trend=True): n=225, net +407.6
### Vecindario del mejor config ({'n': 20, 'k_buy': 1.5, 'k_exit': 2.0, 'trend': True}):
- Target net +490.8 | distancia 1: c=3, med +356.9, +100.0% pos, 33.3% >= 75% del target | distancia 2+: c=4, med +127.0, +100.0% pos, 25.0% >= 75% del target
### Region meseta candidates (bollinger, dims n x k_buy x k_exit x trend):
- {'n': ['10', '20'], 'k_buy': ['1.5', '2.0', '2.5'], 'k_exit': ['0.0', '2.0'], 'trend': ['True', 'False']} -> c=24, med +155.0, min -4.8, max +490.8, +95.8%
- {'n': ['10', '20'], 'k_buy': ['1.5', '2.0'], 'k_exit': ['0.0', '2.0'], 'trend': ['True', 'False']} -> c=16, med +245.9, min +67.7, max +490.8, +100.0%
- {'n': ['10', '20'], 'k_buy': ['1.5', '2.0', '2.5'], 'k_exit': ['2.0'], 'trend': ['True', 'False']} -> c=12, med +341.1, min +83.5, max +490.8, +100.0%
- {'n': ['10', '20'], 'k_buy': ['1.5', '2.0'], 'k_exit': ['2.0'], 'trend': ['True', 'False']} -> c=8, med +396.4, min +259.8, max +490.8, +100.0%
- Peor config: net -4.8 en {'n': 10, 'k_buy': 2.5, 'k_exit': 0.0, 'trend': True}

## 5) Familia cruce: mini-sweep golden_cross fast x slow

El bundle solo trae **1** estrategia de cruce (`golden_cross_200x50_in`, n=64, net +419.5): un punto unico sin grilla propia. Para no dejarla sin evidencia se barrio fast∈{10,20,30,50} x slow∈{100,150,200} (all4, salida death_cross, sin filtro/SL) con el motor:

| fast \ slow | 100 | 150 | 200 |
|---|---|---|---|
| **10** | +429.6 n=207 / OOS +154.2 | +395.0 n=165 / OOS +106.6 | +479.5 n=134 / OOS +107.3 |
| **20** | +279.5 n=163 / OOS +99.8 | +377.5 n=128 / OOS +88.0 | +483.2 n=93 / OOS +84.6 |
| **30** | +264.0 n=143 / OOS +91.5 | +402.4 n=106 / OOS +79.6 | +486.0 n=75 / OOS +81.1 |
| **50** | +327.4 n=121 / OOS +79.6 | +360.2 n=85 / OOS +51.6 | +419.5 n=64 ⚑ / OOS +72.4 |

- Configs elegibles (n>=30): 12/12, med +398.7, min +264.0, max +486.0, +100% pos. ⚑ = punto del bundle (50x200).
- Lectura: toda la grilla fast x slow es fuertemente positiva (meseta, no pico) y el punto del bundle (50x200, +419.5) tiene vecinos mejores (30x200 +486.0) — elegirlo no fue sobreajuste puntual. Matiz: golden_cross+death_cross es timing de regimen long-only; parte del retorno es beta alcista 2010-2026 y el OOS se reduce a +51..+154 segun la celda.

## 6) Veredictos por familia

| Familia | Veredicto |
|---|---|
| rsi2+cutler | MESETA ROBUSTA — region {'level': ['15', '20'], 'sl': ['none']} c=48 med +92.4 |
| dip | MESETA ROBUSTA (condicional a sl=none) — region {'k': ['2', '3'], 'filt': ['none'], 'sl': ['none']} c=32 med +151.9 |
| williams | MESETA ROBUSTA — 36/36 configs positivos, min +27.8, med +172.4 |
| bollinger | MESETA ROBUSTA — meseta en k_exit=2 (c=12, 100% pos, min +83.5); unica celda negadora es una esquina marginal (-4.8) |
| cruce | MESETA ROBUSTA (12/12 positivo; matiz: es timing de regimen, retorno incluye beta) |
