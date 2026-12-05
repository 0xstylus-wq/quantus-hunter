# Torneo de estrategias sobre el universo de 10 activos — desde 2020

Repetición del catálogo enumerable sobre SPY, QQQ, DIA, IWM, EFA, EEM, IEF, TLT, GLD y VNQ, pero
evaluando únicamente **2020-01-02 hasta 2026-12-04**. La historia anterior a 2020 se usa exclusivamente
como warm-up causal de indicadores; no entra en CAGR, drawdown, Calmar ni bootstrap.

Criterio único y ex-ante: **Calmar neto**. Generado por `ranking_u10.py --start 2020-01-02`; números
crudos en `cache/ranking_u10_desde_2020-01-02.json`. No modifica el torneo histórico desde 2004.

## 0. Lectura obligatoria antes del ranking

**“Mejor” no significa aprobada para capital.** De las 55 estrategias elegibles, ninguna tiene exceso
de CAGR significativamente positivo contra la canasta pasiva eq-peso de los 10. Los 54 intervalos
pareados aplicables incluyen el cero; el único sleeve sin bootstrap comparable es `gc10x200@TLT`.

El benchmark desde 2020 es fuerte:

| Referencia | Total neto | CAGR | dd MTM | Calmar | Sharpe |
|---|---:|---:|---:|---:|---:|
| Canasta pasiva eq-peso u10 | +81.4% | 9.00% | 25.77% | **0.349** | 0.657 |

Hay 26 estrategias con Calmar superior al benchmark, pero ninguna supera su umbral de significancia.
Además, este periodo ya fue observado después del torneo anterior: es una ventana retrospectiva más
corta, no un holdout prospectivo limpio.

## 1. Diseño declarado antes de correr

| Elemento | Decisión |
|---|---|
| Universo | Los 10 activos del snapshot canónico `104029214aac…`, through 2026-12-04 |
| Ventana evaluada | **2020-01-02 a 2026-12-04** (1741 sesiones) |
| Historia anterior | Sólo warm-up causal para SMA, RSI, momentum y señales; excluida de todas las métricas |
| Cartera u10 | Capital repartido en 10 sleeves iguales; cada sleeve corre la regla sobre su activo. Momentum/passive/cross usan el libro nativo del lab |
| Métricas | Netas a 5 pb por lado, dd mark-to-market diario al cierre y **Calmar = CAGR/dd como criterio único** |
| Caja | Sin remunerar (P1-2 abierto); se reporta exposición media para identificar estrategias cash-heavy |
| Bootstrap | Bloques pareados de 21 sesiones, 1000 remuestreos, contra la canasta pasiva eq-peso u10 |
| Elegibilidad | n ≥ 30 trades y dd > 0; por debajo queda fuera del ranking principal |

Cobertura: **70 entradas**, igual que el torneo histórico. Hay 55 elegibles; las demás tienen menos de
30 operaciones, Calmar indefinido o son specs `same_close` no causales. Las dos familias `kind_bb` v1
del catálogo siguen fuera por no tener runner dedicado en este torneo.

## 2. Ranking por Calmar neto desde 2020

| # | Estrategia | **Calmar** | CAGR% | dd MTM% | Sharpe | n trades | caja media | CI exceso vs pasiva (pp) | WF histórico W1/W2/W3* |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| — | *Pasivo eq-peso u10 (referencia)* | *0.349* | *9.00* | *25.8* | *0.66* | — | 0% | — | — |
| 1 | `sma50_pullback_3down` | **1.351** | 3.96 | 2.9 | 0.99 | 167 | 90% | [-16.5, +6.9] | 0.58 / 0.10 / 1.42 |
| 2 | `spec::WilliamsR5 QQQ low-close exit sma5` | **0.838** | 14.29 | 17.1 | 0.83 | 641 | 57% | [-4.9, +16.0] | 0.79 / 0.61 / 0.81 |
| 3 | `dip_2down_above200` | **0.768** | 6.92 | 9.0 | 0.85 | 469 | 72% | [-12.8, +9.4] | 0.21 / 0.07 / 0.92 |
| 4 | `rsi2_below_20_fastexit` | **0.728** | 2.26 | 3.1 | 0.63 | 224 | 91% | [-17.5, +4.3] | -0.05 / -0.01 / 0.68 |
| 5 | `spec::QS 5day-low SMA200 exit sma5` | **0.717** | 6.20 | 8.6 | 0.75 | 434 | 72% | [-13.9, +7.9] | 0.17 / 0.22 / 0.73 |
| 6 | `sma100_pullback_3down` | **0.616** | 5.29 | 8.6 | 0.98 | 199 | 88% | [-15.2, +7.8] | 0.40 / 0.12 / 1.94 |
| 7 | `willr80_exit_sma5` | **0.577** | 2.82 | 4.9 | 0.76 | 1798 | 86% | [-17.7, +4.9] | 0.18 / 0.20 / 0.72 |
| 8 | `piloto::dual_momentum_126` | **0.554** | 15.81 | 28.6 | 0.78 | 47 | — | [-4.2, +18.1] | 0.59 / 0.60 / 0.43 |
| 9 | `rsi2_all4_sl3_tp6` | **0.544** | 6.48 | 11.9 | 0.74 | 736 | 54% | [-11.4, +7.3] | 0.47 / 0.56 / 0.51 |
| 10 | `spec::Cutler RSI3-10 QQQ exit sma5` | **0.491** | 9.25 | 18.8 | 0.65 | 448 | 71% | [-9.8, +11.1] | 0.82 / 0.05 / 1.01 |
| 11 | `ibs_buy02_exit08_notrend` | **0.465** | 5.16 | 11.1 | 0.63 | 6442 | 53% | [-12.0, +4.3] | 0.24 / 0.35 / 0.29 |
| 12 | `spec::rsi2_tp6_sl3_lvl20` | **0.444** | 10.18 | 22.9 | 0.77 | 1809 | 30% | [-4.5, +7.8] | 0.59 / 0.64 / 0.35 |
| 13 | `ibs_buy01_exit07` | **0.440** | 2.06 | 4.7 | 0.53 | 3811 | 78% | [-17.6, +3.5] | -0.02 / 0.59 / 0.23 |
| 14 | `spec::cutler_qqq_sl3_tp8` | **0.438** | 11.26 | 25.7 | 0.70 | 417 | 42% | [-8.5, +15.5] | 0.50 / 0.38 / 0.36 |
| 15 | `rsi2_below_10` | **0.423** | 3.74 | 8.8 | 0.60 | 195 | 87% | [-16.2, +5.9] | 0.21 / 0.10 / 0.45 |
| 16 | `rsi2_below_10_x2` | **0.419** | 7.38 | 17.6 | 0.60 | 195 | 87% | [-13.1, +10.5] | 0.20 / 0.10 / 0.45 |
| 17 | `momentum_3up_above200` | **0.409** | 4.60 | 11.2 | 0.55 | 224 | 52% | [-14.3, +5.6] | -0.05 / 0.28 / 0.48 |
| 18 | `dip_3down_atr2sl` | **0.403** | 2.62 | 6.5 | 0.54 | 228 | 88% | [-17.2, +4.9] | 0.30 / 0.07 / 0.43 |
| 19 | `dip_3down_exit_sma50` | **0.403** | 4.55 | 11.3 | 0.58 | 140 | 68% | [-15.5, +6.7] | -0.09 / 0.06 / 0.56 |
| 20 | `spec::IBS QQQ trend rp20 SMA200 hold3d` | **0.396** | 7.66 | 19.3 | 0.66 | 539 | 68% | [-12.2, +10.3] | -0.05 / 0.81 / 0.18 |
| 21 | `rsi2_below_10_all4` | **0.385** | 3.44 | 8.9 | 0.62 | 809 | 86% | [-16.4, +5.2] | 0.19 / 0.01 / 0.79 |
| 22 | `momentum_4up_qqq_exit20` | **0.380** | 6.35 | 16.7 | 0.62 | 146 | 64% | [-14.0, +8.9] | -0.06 / 0.44 / 0.38 |
| 23 | `dip_3down_hold5` | **0.367** | 3.85 | 10.5 | 0.54 | 202 | 82% | [-15.7, +5.4] | 0.12 / 0.28 / 0.38 |
| 24 | `spec::rsi2_lvl15_tp8_sl3_hold30` | **0.357** | 9.14 | 25.6 | 0.70 | 1409 | 28% | [-5.3, +7.0] | 0.71 / 0.61 / 0.33 |
| 25 | `scherman_qqq_only` | **0.353** | 3.40 | 9.6 | 0.45 | 204 | 87% | [-17.6, +6.2] | 0.52 / 0.05 / 0.53 |

\* Las columnas W1/W2/W3 son el walk-forward histórico con warm-up real usado como contexto de
estabilidad (W1 2011-2015, W2 2016-2020 y W3 2021-2026). No son parte de la medición desde 2020.

## 3. La mejor por el criterio único

Por **Calmar neto**, la ganadora del periodo 2020–2026 es:

> **`sma50_pullback_3down`** — Calmar **1.351**, CAGR **+3.96%**, dd MTM **2.93%**, Sharpe 0.99,
> 167 operaciones y exposición media a caja de **90.5%**.

No la declaro ganadora operativa por tres razones explícitas:

1. Su Calmar proviene de un drawdown extremadamente bajo y de estar casi siempre en efectivo; su CAGR
   (+3.96%) queda muy por debajo del pasivo (+9.00%).
2. El CI pareado contra la canasta es **[-16.5, +6.9] pp**: incluye el cero con amplitud.
3. Su WF histórico es inestable: 0.58 / 0.10 / 1.42; el resultado reciente depende fuertemente de W3.

La candidata más defendable para continuar observación —sin convertirla en veredicto— es la segunda:

> **`spec::WilliamsR5 QQQ low-close exit sma5`** — Calmar **0.838**, CAGR **+14.29%**, dd MTM
> **17.05%**, Sharpe 0.83, 641 operaciones y caja media de 56.8%.

Tiene WF histórico positivo en las tres ventanas (0.79 / 0.61 / 0.81) y supera al benchmark tanto en
CAGR como en Calmar dentro de este periodo. Pero su CI sigue siendo **[-4.9, +16.0] pp**, incluye el
cero y la ficha actual es un proxy `lowest_close`, no Williams %R auténtico. Por lo tanto tampoco
merece capital hoy.

## 4. Qué cambia frente al torneo desde 2004

- El ranking reciente cambia porque se elimina gran parte de la historia anterior a 2020; no porque se
  haya cambiado la métrica.
- `sma50_pullback_3down` pasa de Calmar 0.376 en la ventana común larga a **1.351** desde 2020: el
  periodo reciente comprimió su riesgo y elevó artificialmente el cociente al mantenerla casi siempre
  fuera del mercado.
- `WilliamsR5 QQQ` mejora de Calmar 0.409 a **0.838**, pero continúa sin significancia estadística.
- `dual_momentum_126` sobre sus cuatro ETFs originales sube de Calmar 0.218 a **0.554**; sigue con CI
  negativo/incluyendo cero y sólo 47 operaciones en la ventana corta.
- El gc10x200 por activo queda fuera del ranking principal cuando tiene menos de 30 trades; esto es
  consistente con el criterio ex-ante declarado antes de correr.

## 5. ¿Merece paper tracking?

**Todavía no como estrategia aprobada.** Si se quiere avanzar con observación prospectiva, la opción
más razonable es preregistrar una ficha corregida inspirada en WilliamsR5-QQQ, no copiar el proxy ni
elegir `sma50_pullback_3down` sólo por su Calmar de caja.

El camino correcto sigue siendo:

1. reescribir la regla con definición auténtica y ejecución causal;
2. congelar hipótesis, universo, ventana y métrica antes del test;
3. observar prospectivamente desde una fecha posterior a esta investigación;
4. no usar 2020–2026 como holdout limpio, porque ya fue observado en esta corrida.

## 6. Reproducción

```sh
python3 ranking_u10.py --start 2020-01-02
# JSON: cache/ranking_u10_desde_2020-01-02.json
# log:  cache/ranking_u10_desde_2020.log
```

*Generado el 2026-12-05 sobre snapshot canónico `104029214aac…` (through 2026-12-04). Criterio de
ranking: Calmar neto, único y ex-ante. La historia anterior a 2020 se usa sólo como warm-up causal.*