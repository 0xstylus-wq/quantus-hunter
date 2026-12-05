# Walk-forward rodante — Agente E

Protocolo: ventanas expansivas de train, test de 5 años (2011-2015 / 2016-2020 / 2021-2026). Reemplaza el split único 2016. Convención del leaderboard: `net_geo` = media geométrica entre símbolos de ret_net (comisión 5 bps/lado en engine, 10 bps en motores bb), DD máximo por símbolo, n agregado.

| ventana train→test | B&H geo (4 ETFs) |
|---|---:|
| W1 2011-2015 (train 2000-2010) | **+76.8%** |
| W2 2016-2020 (train 2000-2015) | **+119.8%** |
| W3 2021-2026 (train 2000-2020) | **+92.6%** |

## 1. Finalistas con parámetros fijos en las 3 ventanas de test

Por celda: `n | win% | net_geo% | dd máx%`.

| estrategia | W1 2011-2015 || W2 2016-2020 || W3 2021-2026 |
|---|---|---|---|
| dip_3down_nofilter | 114 | 65.8 | +22.6 | 10.2 | 105 | 71.4 | +8.5 | 23.8 | 155 | 65.8 | +69.4 | 6.0 ||
| rsi2_all4_sl3_tp6 | 94 | 45.7 | +22.3 | 12.3 | 111 | 51.4 | +42.8 | 17.7 | 114 | 43.0 | +21.0 | 18.6 ||
| rsi2_below_10_x2 | 39 | 74.4 | +57.8 | 6.3 | 32 | 75.0 | +7.0 | 17.8 | 47 | 72.3 | +18.5 | 12.3 ||
| WilliamsR5-QQQ (web) | 122 | 72.1 | +64.7 | 10.4 | 89 | 73.0 | +58.4 | 6.8 | 142 | 69.7 | +90.8 | 15.4 ||
| Cutler RSI3-10 QQQ (web) | 23 | 65.2 | +18.7 | 5.8 | 17 | 70.6 | +6.2 | 2.8 | 30 | 80.0 | +38.2 | 5.2 ||
| bb20_k15_trend | 99 | 81.8 | +27.7 | 6.9 | 70 | 77.2 | +0.1 | 34.5 | 89 | 73.0 | +14.7 | 8.5 ||
| ibs_buy02_exit08_notrend | 488 | 66.4 | +18.5 | 15.6 | 462 | 66.2 | +21.6 | 34.4 | 618 | 65.5 | +17.2 | 19.1 ||
| dip_3down_tp4_sl2 | 45 | 40.0 | +12.7 | 8.9 | 48 | 50.0 | +46.9 | 12.3 | 56 | 39.3 | +12.7 | 18.1 ||

## 2. Selección walk-forward (qué params se habrían elegido solo con datos pasados)

Criterio de selección: mejor `net_geo` IS dentro del train, exigencia n_IS ≥ 50.

### Familia dip_3down_grid

| ventana | params elegidos (IS net_geo / n) | test: n | wr% | **net_geo%** | dd% | B&H geo% |
|---|---|---:|---:|---:|---:|---:|
| W1 2011-2015 (IS eligió) | k=2, exit=sma3 (+79.2% / n527) | 234 | 63.2 | **+1.8** | 17.8 | +76.8 |
| W2 2016-2020 (IS eligió) | k=3, exit=sma10 (+122.8% / n354) | 97 | 63.9 | **-13.8** | 32.2 | +119.8 |
| W3 2021-2026 (IS eligió) | k=2, exit=sma3 (+86.6% / n1016) | 275 | 62.9 | **+22.6** | 13.0 | +92.6 |

### Familia rsi2_tp_sl_grid

| ventana | params elegidos (IS net_geo / n) | test: n | wr% | **net_geo%** | dd% | B&H geo% |
|---|---|---:|---:|---:|---:|---:|
| W1 2011-2015 (IS eligió) | level=15, tp=6, sl=3 (+30.1% / n177) | 94 | 45.7 | **+22.3** | 12.3 | +76.8 |
| W2 2016-2020 (IS eligió) | level=15, tp=6, sl=3 (+61.2% / n293) | 111 | 51.4 | **+42.8** | 17.7 | +119.8 |
| W3 2021-2026 (IS eligió) | level=15, tp=6, sl=3 (+117.7% / n410) | 114 | 43.0 | **+21.0** | 18.6 | +92.6 |

## 3. Veredicto de consistencia por finalista

| estrategia | W1 | W2 | W3 | ¿positivo en las 3? | tendencia intertemporal |
|---|:-:|:-:|:-:|:-:|---|
| dip_3down_nofilter | ✅ | ✅ | ✅ | **sí** | positivo siempre pero muy irregular (+22.6 / +8.5 / **+69.4**): no decae, se *acelera* en 2021-2026; el pico W3 con dd 6% sugiere que la reversión sin filtro funciona justo en el régimen inflación/2022-bear |
| rsi2_all4_sl3_tp6 | ✅ | ✅ | ✅ | **sí** | positivo siempre (+22.3 / +42.8 / +21.0): borde de meseta, estable pero modesto; W2 (crash 2020) es su mejor ventana |
| rsi2_below_10_x2 | ✅ | ✅ | ✅ | **sí** | positivo siempre pero n pequeño por ventana (32-47 trades) y el x2 amplifica ruido: +57.8 → +7.0 → +18.5, muy inestable; la consistencia real está en la versión x1 |
| WilliamsR5-QQQ (web) | ✅ | ✅ | ✅ | **sí** | **la más consistente**: +64.7 / +58.4 / **+90.8**, dd ≤ 15.4% siempre y mejorando en el régimen reciente; n alto en las 3 ventanas |
| Cutler RSI3-10 QQQ (web) | ✅ | ✅ | ✅ | **sí** | positivo siempre pero n bajísimo por ventana (17-30 trades): +6.2 en W2 es ruido; señal válida, muestra insuficiente para confiar |
| bb20_k15_trend | ✅ | ✅ | ✅ | **sí** | casi muere en W2 (+0.1 con dd 34.5% — el filtro SMA200 la dejó expuesta en el crash de marzo-2020); se recupera en W3 pero es frágil entre ventanas |
| ibs_buy02_exit08_notrend | ✅ | ✅ | ✅ | **sí** | extraordinariamente consistente (+18.5 / +21.6 / +17.2, n≈500-600/ventana) pero siempre un tercio del B&H: edge plano y pequeño, no decae |
| dip_3down_tp4_sl2 | ✅ | ✅ | ✅ | **sí** | positivo siempre (+12.7 / +46.9 / +12.7): pico en W2, vuelve al suelo en el régimen reciente; TP/SL fijos no estabilizan la familia |

### Selección walk-forward: ¿qué habría hecho un analista sin ver el futuro?

- **dip_3down grid (12 configs)**: la selección IS cambia cada ventana (k=2, exit=sma3, k=3, exit=sma10, k=2, exit=sma3) y el OOS es malo: **+1.8% / -13.8% / +22.6%**. El selector IS persigue picos (sma3 y sma10, las dos salidas que el sweep A ya marcó como trampa) en vez de la meseta k=3/sma5. **Optimizar params IS dentro de esta familia NO generaliza: es la prueba más clara de overfitting del pipeline.**
- **rsi2 tp_sl grid (8 configs)**: elige `level=15, tp=6, sl=3` en las 3 ventanas y entrega **+22.3% / +42.8% / +21.0%** — exactamente el finalista fijo. La familia tiene un edge genuino y la elección IS es *estable* (mismo winner en los 3 trains): selección walk-forward honesta = resultados replicados.

## 4. ¿Qué edges sobreviven el régimen reciente 2021-2026 (inflación, bear 2022, bull IA)?

B&H geo en W3 = **+92.6%**. Sobrevivientes con edge real y creciente:

- **WilliamsR5-QQQ (lowest_close n=5 → exit sma5, sin filtro)**: +90.8% en W3 (la mejor ventana de las 3), dd solo 15.4%, wr ~70% estable. El edge buy-weakness-en-momentum es el único que *mejora* en el régimen reciente.
- **dip_3down sin filtro ni SL**: +69.4% con dd 6.0% en W3 — el 2022 bear y los dips de 2024/2025 le dieron carne; ojo: su historial interventanas es errático, la supervivencia reciente no garantiza estabilidad futura.
- **IBS buy<0.2/exit>0.8**: +17.2% con n=618 — edge pequeño pero estadísticamente sólido en las 3 ventanas; es el único candidato cuyo tamaño de efecto (~+18%/5años geo) es demasiado estable para ser suerte, aunque pierde 4-5x contra B&H.
- **rsi2_all4_sl3_tp6**: +21.0% en W3 — sobrevive el nuevo régimen pero sin crecer; confirmado como la única familia donde la selección paramétrica walk-forward funciona.

No sobreviven / frágiles:

- **bb20_k15_trend**: +0.1% en W2 con dd 34.5% — el filtro SMA200 la mantuvo comprada en el crash de 2020; la regla viral de reddit no es robusta entre ventanas.
- **rsi2_below_10_x2**: +7.0% en W2 con n=32 — el apalancamiento x2 sobre una señal de baja frecuencia convierte vacíos de señal en ventanas muertas; no es un edge, es beta con suerte.
- **Cutler RSI3-10**: +6.2% (n=17) — imposible distinguir señal de ruido a este n por ventana; el +448% full-sample del leaderboard está dominado por W3.

**Conclusión Agente E**: con el split único 2016 los finalistas parecían uniformemente fuertes; el walk-forward en 3 ventanas revela que solo **WilliamsR5-QQQ, rsi2 TP6/SL3 y IBS** tienen edges consistentes a través de todos los regímenes — y aun así ninguno supera al B&H geo (+77/120/93%) en ninguna ventana. La selección paramétrica IS solo es fiable en la familia rsi2; en dip_3down el selector IS compra las trampas del grid (sma3/sma10) y pierde dinero OOS.
