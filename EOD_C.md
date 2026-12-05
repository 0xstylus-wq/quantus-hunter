# EOD / Overnight — Agent C (2026-12-02)

Script: `eod.py` · datos: `cache/eod_results.json`
Universo SPY/QQQ/DIA/IWM, 2000-01-03 → 2026-12-02 (6770 filas SPY). Comisión **0.05% por lado en cada
trade** (entrada y salida), relleno pesimista: se compra exactamente el `adjclose` del día *i* y se vende
exactamente el `open` ajustado de *i+1*. Warmup 200 filas para que SMA200/RSI estén completos.
`net_geo` = media geométrica de la curva neta de los 4 ETFs; DD = drawdown máximo de esa misma curva por
símbolo (se reporta el peor).

## T0 — Punto de partida: la descomposición es real (bruta, sin comisión)

| símbolo | overnight (close→open) | intradía (open→close) | close-to-close |
|---|---:|---:|---:|
| SPY | +461% | **+51%** | +769% |
| QQQ | +1338% | **−33%** | +908% |
| DIA | +331% | +103% | +793% |
| IWM | +2012% | **−60%** | +755% |

Confirmado: el retorno está concentrado en el tramo nocturno y la pierna intradía es negativa en QQQ/IWM.
El problema no es la tesis, es que capturarla exige **operar todas las noches**.

## T1 — Overnight ingenuo (comprar cierre *i*, vender open *i+1*, TODAS las noches)

| símbolo | noches | win% | bruto | **neto** | DD | comisión pagada |
|---|---:|---:|---:|---:|---:|---:|
| SPY | 6569 | 44.9 | +460% | **−99%** | 99.3% | ~657% del notional |
| QQQ | 6569 | 47.6 | +1318% | **−98%** | 98.3% | ~657% |
| DIA | 6569 | 43.8 | +330% | **−99%** | 99.4% | ~657% |
| IWM | 6468 | 46.8 | +2070% | **−97%** | 97.0% | ~647% |

`net_geo = −98.7%`, DDmax 99.4%, **26 175 trades**. La comisión composta (0.9995^13 138 ≈ 0.0014) se come
el +460…+2070% bruto: cada noche hay que pagar 0.1% de ida y vuelta sobre un retorno medio por noche de
**0.006–0.010%** en SPY. La comisión es ~5–10× el edge bruto por operación.

## T2 — Overnight con filtro de régimen (decisión tomada en el cierre *i*, sin lookahead)

| variante | noches totales | net_geo | DDmax | SPY | QQQ | DIA | IWM |
|---|---:|---:|---:|---:|---:|---:|---:|
| close>SMA50 | 17 195 | −94.0% | 96.8 | −97/96.6 | −93/93.1 | −97/96.8 | −83/83.8 |
| close>SMA200 | 19 206 | −93.2% | 97.2 | −95/95.3 | −89/89.0 | −97/97.2 | −87/87.1 |
| SMA50>SMA200 | 19 110 | −93.1% | 97.2 | −95/95.2 | −87/87.4 | −97/97.2 | −89/89.6 |
| close>SMA200 y RSI14>50 | 14 568 | **−90.7%** | 95.1 | −94/94.3 | −88/87.7 | −95/95.1 | −79/78.9 |

Los filtros recortan ~25–45% de las noches y mejoran el resultado (menos comisión quemada), pero siguen
destruyendo la cuenta: **ninguna variante de régimen sobrevive**. El filtro bueno no existe porque el edge
por noche es más pequeño que el coste por noche.

## T3 — "Buy the dip al cierre" (la afirmación de El Minero, versión overnight)

| variante | noches | net_geo | DDmax | SPY | QQQ | DIA | IWM |
|---|---:|---:|---:|---:|---:|---:|---:|
| solo día bajista (c< c₋₁) | 11 923 | −72.9% | 80.9 | −75/77.5 | −71/74.7 | −79/80.9 | −64/69.5 |
| día bajista **y** close>SMA200 | 8 221 | **−54.2%** | 69.6 | −57/58.7 | −50/54.4 | −68/69.6 | −36/49.5 |

Es la mejor familia de las filtradas: el filtro reduce a 1/3 las noches y aun así pierde −54%. La
selección del *setup* sí aporta (de −98.7% a −54.2%), pero no compensa 8 000 comisiones.

## T4 — Efecto de fin de semana / calendario, modelado exactamente

| variante | trades | net_geo | DDmax | SPY | QQQ | DIA | IWM |
|---|---:|---:|---:|---:|---:|---:|---:|
| (a) largo **lun-open → vie-close** | 4 878 | **+53.8%** | 84.9 | +70/65.6 | +23/84.9 | +126/51.5 | +19/59.9 |
| (b) todas las noches **menos** la de finde (no se cruza viernes-cierre→lunes-open) | 20 928 | −96.7% | 98.1 | −98/97.8 | −95/95.7 | −98/98.1 | −94/94.3 |
| (c) solo la noche de finde (vie-cierre→lunes-open) | 5 247 | −59.3% | 71.2 | −65/69.5 | −57/67.2 | −68/71.2 | −43/51.7 |

Lectura: la noche de fin de semana **no es un efecto aprovechable** — sola pierde (−59% neto por comisión)
y al excluirla apenas se mejora el ingenuo (−98.7 → −96.7%). El único miembro de la familia con resultado
positivo en el periodo completo es (a), que además **no es una estrategia overnight**: mantiene posición
intradía y solo está plana el fin de semana, con 4 878 trades (~2/3 menos que el ingenuo).

## T5 — Pierna complementaria (qué se captura realmente)

| variante | n | net_geo | DDmax |
|---|---:|---:|---:|
| plano de noche, largo open→close **todos** los días | 26 179 | −99.9% | 99.9 |
| intradía del día siguiente a las noches `close>SMA200` (mismo set de días) | — | −99.5% | 99.7 |
| intradía del día siguiente a las noches `dip+SMA200` | — | −92.0% | 94.6 |

Con comisión, **ambas piernas por separado son ruinosas** aunque la suma (B&H, sin operar) gane +769%.
El overnight es sistemáticamente *menos* malo que el intradía en los mismos días (−54 vs −92; −93 vs −99),
lo cual reproduce el hallazgo de la fase 1: el premio nocturno existe, pero su magnitud (~0.01%/noche) es
del mismo orden que el coste de transacción, no un múltiplo de él.

## T6 — Split IS(<2016)/OOS(≥2016), top-3 candidatos de T2–T4 por net_geo del periodo completo

Ranking full-period: `cal_mon_fri` +53.8% · `dip_above200` −54.2% · `dip_nofilter` −72.9% ·
`above200_rsi50` −90.7% · `sma50gt200` −93.1% · `above200` −93.2% · `above50` −94.0% · `no_weekend` −96.7%.

| variante | IS net_geo | IS DDmax | **OOS net_geo** | OOS DDmax |
|---|---:|---:|---:|---:|
| lun-open→vie-close | −23.4% | 84.9 | **+104.3%** | 36.0 |
| dip overnight + SMA200 | −23.9% | 37.2 | **−35.9%** | 48.9 |
| dip overnight sin filtro | −53.7% | 59.1 | **−36.2%** | 52.2 |

Referencia B&H en el mismo warmup: IS net_geo +120.6% (DDmax 76.8) / OOS net_geo +283.6% (DDmax 41.1);
**B&H SPY IS +102% (DD 55.2), OOS +304% (DD 33.7)**.

El único candidato positivo en OOS es el calendario lun-vie, y su historial es inestable: pierde dinero en
IS (−23%) y gana en OOS (+104%). En SPY, 17 de 27 años son positivos — no es una regularidad estable, es
la exposición beta del periodo 2016-2026.

## T7 — Sensibilidad a huecos largos (noches con >3 días calendario: festivos)

| variante | noches | net_geo | vs sin filtro de hueco |
|---|---:|---:|---:|
| naive, gap≤3d | 25 475 | −98.3% | −98.7% |
| dip+SMA200, gap≤3d | 8 006 | −51.8% | −54.2% |
| dip sin filtro, gap≤3d | 11 612 | −69.0% | −72.9% |

Quitar los huecos multi-día (donde el "overnight" captura noticias de varios días) mejora ~2-4 puntos y no
cambia la conclusión: sigue siendo ruinoso. El resultado **no depende** del truco de los festivos largos.

## T8 — Comisión de equilibrio y control de baja rotación

Comisión por lado necesaria para que cada variante quede en 0 neto (pagamos 0.05%):

| variante | comisión break-even/lado | pagamos |
|---|---:|---:|
| naive todas las noches | **0.017%** | 0.05% |
| close>SMA200 | 0.022% | 0.05% |
| dip + SMA200 | **0.031%** | 0.05% |

Es decir: la mejor variante overnight necesitaría operar a **un tercio de nuestra comisión** solo para
empatar. Con comisiones reales de bróker minorista (0.03-0.10% + spread) el resultado es todavía peor; ni
siquiera con coste cero por lado se acerca al B&H (+461% SPY bruto vs +769% close-to-close).

Control con la **misma tesis end-of-day pero baja rotación** (4 cierres caídos → comprar cierre, mantener
5 días, ~2.3 trades/año por símbolo):

| periodo | net_geo | DDmax | SPY | QQQ | DIA | IWM |
|---|---:|---:|---:|---:|---:|---:|
| full 2000-2026 (562 trades) | **+116.9%** | **26.8** | +133/14.2 | +147/24.6 | +144/10.8 | +58/26.8 |
| IS <2016 | +81.9% | 26.8 | +69/14.2 | +228/23.2 | +46/10.8 | +36/26.8 |
| **OOS ≥2016** | **+20.5%** | **23.6** | +40/9.0 | −19/23.6 | +59/7.5 | +17/17.0 |

Misma idea (comprar en el cierre tras caídas), 47× menos trades → pasa de −54% a **+117%** y DD de 70% a
**27%**. El coste, no la señal, es lo que separa ambos mundos.

## Veredicto

1. **Ninguna variante overnight pura sobrevive a comisiones.** Naive: +460/+1318/+330/+2070% bruto se
   convierte en −97…−99% neto con 6 569 noches por ETF. Filtros de régimen (SMA50, SMA200, cruce de
   medias, RSI14>50) mejoran a −90/−94% y siguen destruyendo el capital. El "buy the dip al cierre" es la
   menos mala (−54.2% net_geo con filtro SMA200) pero su OOS también es negativo (**−35.9%**). La familia
   completa queda **descartada como estrategia ejecutable**.

2. **La mejor variante encontrada en el test pedido** es `dip overnight + close>SMA200` (8 221 noches,
   net_geo −54.2%, DDmax 69.6; SPY −57%/58.7) — negativa neta, IS y OOS. La única variante positiva del
   periodo completo es **lun-open→vie-close** (+53.8% full, **+104.3% OOS**, DDmax 36.0), pero (i) pierde
   −23.4% en IS, (ii) su DD histórico es 84.9%, (iii) no captura el overnight: está plana solo el finde y
   se lleva la pierna intradía completa (+51/+103%), que es justo lo negativo del hallazgo original, y
   (iv) +104% OOS con DD 36 sigue por debajo de B&H SPY OOS **+304%/DD 33.7**. No entra en el leaderboard.

3. **Comparación con las referencias.** B&H SPY: full +711%, OOS +336% (nuestro warmup da +769/+304 por
   empezar en la fila 200), DD ~55%. Líder del leaderboard `dip_3down_nofilter`: **+215% net_geo, DD 28.8**.
   Ninguna variante overnight se acerca: el mejor número positivo de esta familia (+54%) es 4× menor que
   el líder con un DD 3× mayor.

4. **Diagnóstico cuantitativo (el hallazgo útil).** Edge bruto por noche ≈ 0.006-0.010% en SPY; coste por
   ida y vuelta = 0.10%. Break-even de comisión: **0.017%-0.031% por lado** según variante, es decir hay que
   operar a ⅓ del coste asumido solo para empatar. El retorno overnight real explica el *éxito* de las
   estrategias end-of-day de baja rotación (dip_3down, RSI2: entrar al cierre y mantener varios días) — no
   la conveniencia de rodar todas las noches.

5. **Recomendación para el pipeline**: cerrar la rama "hold overnight" como familia perdedora y migrar su
   intuición a reglas con horizonte ≥3-5 días. El control `4down_hold5` (+117% full / +20.5% OOS, DD 26.8)
   confirma que la tesis end-of-day es rentable solo cuando el número de trades cae dos órdenes de
   magnitud; su OOS sigue sin batir al líder del leaderboard, así que no se promueve.
