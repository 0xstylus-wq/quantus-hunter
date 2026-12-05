# Williams %R auténtico sobre QQQ — veredicto tras corregir el proxy

Fecha: 2026-12-05. Snapshot canónico `104029214aac…` (through 2026-12-04).
Fuente de la hipótesis: `RANKING_U10_DESDE_2020.md` (torneo 2020–2026, commit `c4b0e57`).

## 1. El problema del proxy

En el torneo u10 desde 2020, la entrada `spec::WilliamsR5 QQQ low-close exit sma5` apareció como
la segunda mejor por Calmar neto (**0.838**, CAGR +14.29%, dd 17.1%). Pero su ficha era un proxy
`lowest_close`, **no** Williams %R auténtico. La implementación correcta vive en `bb_extra2.willr_n`
(ya migrada a dd MTM): `%R = (HH_n - C) / (HH_n - LL_n) * 100`, compra cuando `%R >= umbral`,
salida al cierre por encima de la SMA de salida.

## 2. Qué se hizo

1. Se registró la regla auténtica en `lab/registry.py` como piloto `willr5_90_exit_sma5`
   (familia *reversión*, universo QQQ, base `willr_n=5, buy_above=90, exit_sma=5`).
2. Se añadió `lab/research.willr_book`: libro diario causal que replica la máquina de estados de
   `run_bb_kind` (señal al cierre i, ejecución en apertura i+1; comprar sólo estando plano, vender
   sólo estando invertido), con atribución overnight/intraday y fees sobre noción operada. El libro
   arranca plano en 1.0 en la primera rueda evaluada; la historia previa a `start` es sólo warm-up de
   indicadores (igual que `lab.portfolio.simulate`).
3. Se congeló el plan `research/pilots/willr5_qqq_sma5.json` (ronda 3) y se corrió el pipeline
   auditable completo: réplica + ventana 2020–2026 + bootstrap pareado vs pasivo QQQ.

## 3. Resultados (netos, 5 pb por lado; caja sin remunerar, convención u10)

### Réplica de la regla auténtica (base willr5≥90/SMA5), 2020-01-02 a 2026-12-04

| Métrica | Williams %R(5) auténtico | Proxy lowest_close (torneo) | Pasivo QQQ |
|---|---:|---:|---:|
| CAGR | **+5.64%** | +14.29% | +18.19% |
| dd MTM | **18.26%** | 17.05% | 35.12% |
| Calmar | **0.309** | 0.838 | 0.518 |
| Sharpe | 0.436 | 0.834 | — |
| Operaciones (fills/2) | 91 | 641* | 1 |

\* El proxy operaba otra regla distinta; no es comparable operación a operación.

La réplica del pipeline coincide con el cálculo manual (delta CAGR/dd ≈ -0.00 puntos): el libro
`willr_book` está conciliado contra `run_bb_kind`.

### Ventana de prueba (variante willr_n=14 vs base willr_n=5), 2020–2026

| Cartera | CAGR neto | dd MTM | Fills |
|---|---:|---:|---:|
| candidate (willr14) | 4.21% | 18.26% | 126 |
| original (willr5) | 5.64% | 18.26% | 182 |
| passive QQQ | 18.19% | 35.12% | 1 |
| risk (vol-target 14.58%) | 15.04% | 21.61% | 1741 |

- **Decisión: inconclusa.** IC pareado del exceso de CAGR vs pasivo QQQ: **[-33.30%, +2.76%]** —
  incluye el cero con amplitud y sesgo negativo.
- Predicción `lower_turnover` cumplida (willr14 rota menos), pero eso no constituye edge.

## 4. Veredicto

**El Williams %R auténtico NO reproduce la fortaleza del proxy.** La cifra Calmar 0.838 del torneo
era un artefacto de una regla distinta (`lowest_close`). La regla real:

- Gana mucho menos que el pasivo QQQ en CAGR (5.6% vs 18.2%) y su Calmar (0.309) queda por debajo
  del propio pasivo (0.518).
- Su exceso de CAGR frente al benchmark no es significativo; el intervalo incluye cero y tiende a
  negativo.
- La sobreventa extrema de %R(5) en QQQ no conserva una ventaja de reversión explotable neta de
  costes en este periodo.

**No hay evidencia para paper tracking ni para capital.** La hipótesis queda descartada como
candidata; si se quisiera seguir explorando la familia de reversión sobre QQQ, haría falta un
diseño nuevo preregistrado, no reetiquetar esta regla.

## 5. Artefactos

- Plan congelado: `research/pilots/willr5_qqq_sma5.json`
- Registro: `lab/registry.py` (`willr5_90_exit_sma5`)
- Libro causal: `lab/research.willr_book`
- Run auditable: `research-state/runs/590a7f33…/` (spec, results, informe, libros por cartera)
- Tests: `test_lab_motor`, `test_lab_workflow` (8/8), `test_bb_mtm` (5/5), `test_engine`,
  `test_vol_target_dm` (8/8) — todos en verde.

*Generado el 2026-12-05. Criterio único: Calmar neto; bootstrap pareado de bloques de 21 sesiones.*
