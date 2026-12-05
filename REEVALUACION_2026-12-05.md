# Re-evaluación integral post-merge — 2026-12-05

Re-cálculo completo de datos y estrategias con el motor corregido (PRs #2/#3/#4) y los
datos canónicos versionados. Ejecutado por `reevaluar.py`; números crudos en
`cache/reeval_2026-12-05.json`. Ningún artefacto publicado fue modificado: este documento
es la capa de re-evaluación que los banners de `LEADERBOARD.md` y
`EVALUACION_PENDIENTES.md` exigían.

## 0. Estado del repo (corrección de gobernanza)

Los PRs **#2, #3 y #4 nunca tocaron `main`**: se mergearon en cadena entre ramas
(#2 → `audit/quant-strategy-review-2026-12-05`, #3 → `lab/motor-datos`,
#4 → `lab/metodo-qwen`). El estado integrado final vivía en `origin/lab/metodo-qwen`
(= árbol idéntico a `origin/lab/pilotos`, superset verificado de todas las ramas).

Acción tomada: `main` fast-forward e74aa0c → 2705b4a (+12 commits, 141 archivos) y push
a origin. Las ramas lab/audit quedan subsumidas (su contenido está íntegro en main);
pueden limpiarse cuando el dueño del repo lo decida.

| PR | Rama origen | Contenido |
|---|---|---|
| #2 | `lab/motor-datos` | ddb903a ejecución causal + libros diarios reconciliados contra snapshots versionados; 2ee14e1 composición de la referencia de riesgo anclada al inicio de evaluación |
| #3 | `lab/metodo-qwen` | 30694af skills versionadas, registry, journal y workflow paper; e16572e procedencia de ejecución pineada + calendario de rotación publicado |
| #4 | `lab/pilotos` | 87a4bb9 hipótesis prerregistradas (cruce/momentum) con ventanas cronológicas; 46128b1 congelado de hipótesis idénticas para la ronda corregida; fbd8be7 libros piloto, evidencia retrospectiva e historial portable |

## 1. Verificación de código

Los cuatro suites prescritos en `QWEN.md` pasan sobre el estado mergeado:

- `test_engine.py` — TODOS PASAN
- `test_vol_target_dm.py` — 8/8 (incluye desplazamiento anti-lookahead)
- `test_auditoria_p0.py` — P0-1, P0-5, P0-6 con tests de regresión
- `unittest discover -p 'test_lab*.py'` — 8/8

### Estado de los hallazgos de la auditoría estratégica (P0/P1)

| Ítem | Estado tras los PRs | Evidencia |
|---|---|---|
| P0-1 drawdown solo en fronteras de trade | **Corregido en engine.py** (`_mtm_drawdown` diario, incluye última barra y shorts); **PARCIAL**: runners `bb_extra.py`/`bb_extra2.py` NO migrados — sus dd siguen subestimados | test_auditoria_p0; filas bb del top-10 muestran dd idéntico viejo/nuevo (§3.A) |
| P0-2 DSR es un no-op | **Abierto** en la vía de mining. El método nuevo (prerregistro + selección congelada antes del test + CI pareado) lo reemplaza solo para pilotos registrados | `lab/research.py` reserve/freeze |
| P0-3 bootstrap sin H0 | **Parcial**: `excess_interval` es CI pareado de bloques de 21 sesiones sobre el exceso de CAGR, pero es diagnóstico retrospectivo condicional a la selección; falta test formal contra H0 (White RC) | QWEN.md línea 9 lo declara explícitamente |
| P0-4 sesgo de selección (filtrar en muestra completa y luego WF) | **Estructuralmente corregido** para el flujo lab (hipótesis congelada, selección escrita antes del test, prueba prospectiva tras freeze). Los 126 supervivientes viejos siguen seleccionados in-sample → su re-corrida es informativa, no prospectivamente limpia | §3.B |
| P0-5 look-ahead en exit `death_cross` | **Corregido** (detecta cruce con cierres j-1/j-2, ejecuta al open de j; checks de salida reordenados antes de SL/TP intra-bar) + test | diff engine.py; §3.E muestra el colapso del gc10x200 |
| P0-6 join por nombre ambiguo en validación profunda | **Corregido** (join por firma md5, sin fallback silencioso; 126/126 supervivientes reconstruidos, 0 pérdidas) | diff mine_validate.py/mine_filter.py; §3.B |
| P0-7 fórmula PnL short sesgada | **Corregido** (`(1 − exit/entry)` + dd MTM para shorts) | diff mine_short.py |
| P1-1 walk-forward sin warm-up | **Abierto**: el harness viejo sigue corriendo ventanas puras de test (SMA indefinidas al inicio). El método lab lo resuelve con historia completa + start/end | §3.A caveat |
| P1-2 tasa libre de riesgo ausente | **Parcial**: los libros lab remuneran caja a DFF y cobran DFF+100pb sobre deuda; las métricas del engine siguen sin rf | `lab/portfolio.py` |
| Rec. #7 estimador Corwin-Schultz roto | **Abierto** en la vía de stress de costes de mining; el método lab usa convención fija de 100 pb de borrow declarada | costs.py / manifest.json |
| Rec. #8 holdout intocable | **Solo posible prospectivamente**: tras congelar regla (ronda 3+). Nada prospectivamente limpio existe aún | research/README.md |

Cambios arquitectónicos adicionales verificados: `costs.py` delega ahora al engine
(fuente única del loop, elimina divergencias de paridad); `dual_momentum.py` corre sobre
`lab.portfolio.simulate`; entrada obligatoriamente causal (`next_open`, `same_close` lanza
error); gap-through en stops; re-entrada en la barra de salida (`i = exit_i`).

## 2. Re-evaluación de datos

- Snapshot viejo `f17f301e…` (usado por la ronda 2 de pilotos): **verificado byte-a-byte**
  con `lab.market.verify` — íntegro, through 2026-12-04. Se conserva para reproducibilidad.
- Refresh ejecutado (`python3 update_data.py`, fuentes Yahoo+FRED en vivo): generó snapshot
  canónico nuevo **`104029214aac…`** (through 2026-12-04, 10 símbolos + DFF, verificado).
  Diff vs el viejo: **solo precisión float del adjclose (~1e-7 relativo)**; OHLC, filas y
  calendario idénticos. Ningún veredicto depende de esa diferencia (§3.D lo confirma:
  vol_target reproduce al decimal).
- `data/*.csv` legacy re-sincronizados desde el snapshot canónico (SPY/QQQ/DIA/IWM ya
  existían con precisión vieja; EEM/EFA/GLD/IEF/TLT/VNQ se agregan por primera vez arriba).
- DFF al día a 2026-12-04. La última rueda completada es la del corte: no hay datos faltantes.

Conclusión: **los datos son ahora una fuente versionada, verificable y actual**; los
resultados de mining viejos se calcularon sobre CSVs con precisión levemente distinta e
imposibles de reconciliar byte-a-byte (ya no aplica).

## 3. Estrategias re-evaluadas con el motor corregido

Convenciones: net_geo = media geométrica entre símbolos de ret_net (%); dd = máx por símbolo;
comisión 5 pb/lado; ventana común ALL4 2000-05-26 → 2026-12-04 (26.52 años).

### A. Top-10 walk-forward postfix (specs de `cache/walkforward_postfix.py`)

| Estrategia | n viejo→nuevo | net_geo viejo→nuevo | dd viejo→nuevo | veredicto viejo→nuevo |
|---|---|---|---|---|
| Cutler RSI3-10 QQQ exit sma5 | 448→448 | +1149.2→+1150.2 | 24.4→**28.2** | COLAPSO→COLAPSO |
| WilliamsR5 QQQ low-close (proxy) | 617→**641** | **+709.7→+589.0** | 34.5→**44.8** | ESTABLE→ESTABLE |
| golden_cross_200x50_in (#3 en_cross) | 64→64 | +419.5→+422.1 | 41.5→**50.5** | DEGRADADA→DEGRADADA |
| bb20_2_trend_exit_upper † | 225→225 | +407.6→+406.1 | 29.4→29.4 | DEGRADADA→DEGRADADA |
| dip_2down_nosl_all4 | 2532→**2553** | +361.7→+347.7 | 44.2→**51.0** | **ESTABLE→DEGRADADA** |
| ibs_buy02_exit08_notrend † | 2775→2777 | +344.4→+353.6 | 48.3→48.3 | ESTABLE→ESTABLE |
| willr5_90_exit_sma5 † | 1400→1398 | +313.4→+314.6 | 23.5→23.5 | ESTABLE→ESTABLE |
| rsi2_lvl15_tp8_sl3_hold30 | 1182→**1409** | +290.5→+265.8 | 59.0→**75.1** | ESTABLE→ESTABLE |
| cutler_all4_exitsma5 | 1747→1750 | +264.7→+269.9 | 31.0→**37.7** | DEGRADADA→DEGRADADA |
| rsi2_tp6_sl3_lvl20 | 1526→**1809** | +220.8→+223.7 | 52.2→**66.8** | ESTABLE→ESTABLE |

† runner bb_extra2: **dd aún en convención vieja** (frontera de trade) — P0-1 pendiente allí;
su dd/Calmar sigue subestimado hasta migrar el runner.

Lectura: 9/10 veredictos sobreviven al motor corregido, pero con **drawdowns MTM
sensiblemente mayores** (+4 a +16 pp en las filas de engine) → los Calmar publicados eran
optimistas. El cambio duro es `dip_2down_nosl_all4`: W2 cae de +21.9 a **+18.3 (< umbral 20)**
→ DEGRADADA. La fila #2 (proxy WilliamsR5) se degrada además en neto (−17%): la recomendación
de degradarla (rec. #10 de la auditoría) queda confirmada empíricamente.

Ventanas del caso que cambió (dip_2down): W1 +63.0→+60.1, W2 +21.9→**+18.3**, W3 +55.5→+58.5.

### B. 126 supervivientes DSR (recomendación bloqueante #1 de la auditoría)

Re-corridos los 126/126 con join por firma md5 (P0-6): **cero specs perdidas** — antes el
80% se validaba contra la spec equivocada.

| Métrica | Convención vieja (frontera de trade) | Nueva (MTM diario) |
|---|---|---|
| dd medio del set | 8.38% | **58.4%** |
| Calmar máximo | 23.9 (la auditoría reportaba 93–527 según anualización) | **0.242** |
| Supervivientes con Calmar < 2 | — | **126/126** |
| Top-10 por net_geo | — | overlap 9/10 (ranking estable) |

El criterio de éxito de la auditoría ("las 126 deben pasar a valores plausibles < 2; si el
ranking cambia radicalmente, todo lo anterior es inválido") se cumple: **el ranking por retorno
casi no cambia, pero toda la capa de riesgo-calmar publicada era un artefacto** del dd medido
solo al cerrar trades. Ninguna superviviente muestra edge ajustado por riesgo distinguible.

### C. dual_momentum (runner nuevo sobre `lab.portfolio.simulate`)

| Variante | Publicado (CAGR/dd/Calmar) | Nuevo (CAGR/dd/Calmar) |
|---|---|---|
| lb=63, top1, abs | +4.68 / 45.6 / 0.10 | +4.18 / 45.0 / 0.093 |
| **lb=126, top1, abs** | **+8.84 / 50.4 / 0.18** (swaps 108) | **+8.67 / 47.6 / 0.182** (swaps 108 ✓) |
| lb=189, top1, abs | +7.94 / 31.1 / 0.26 | +7.00 / 32.7 / 0.214 |
| lb=126, top2, abs | +8.93 / 45.4 / 0.20 | +9.04 / 42.3 / 0.214 |
| skip=0 (lb126) | Calmar 0.14 | 0.134 ✓ (skip-month sigue siendo parte del factor) |
| B&H eq-peso ref | +8.96 / 54.0 / 0.17 | +8.95 / 54.0 / 0.166 ✓ |

Walk-forward (params fijos): W1 Calmar 0.72→**0.678**, W2 0.71→**0.783**, W3 0.31→**0.338**.
**El headline sobrevive: en W2 la estrategia bate al B&H eq-peso en CAGR (+22.4 vs +17.3) y en
dd (28.6 vs 34.8).** Stress de costes: 5 pb→0.182, 15 pb→0.166, 30 pb→**0.142** (el modelo
nuevo resiste mejor los 30 pb que el viejo publicado 0.10; break-even ~30 pb/lado).

Matices: las cifras difieren levemente de las publicadas por convención de libro (fills al
open con fee sobre notional post-fee, anclaje de cadencia a historia común) — todas dentro
de ±0.6 pp de CAGR. **Pero** bajo el criterio congelado del método lab (ronda 2), las nueve
comparaciones por ventana quedaron **inconclusas**: ninguna variante califica para paper
tracking (§3.E). La convicción "ALTA" de EVALUACION_PENDIENTES debe degradarse a
"prometedora, no probada prospectivamente".

### D. vol_target (runner dedicado — sin cambios en los PRs)

Chequeo de estabilidad: **reproducción exacta** al decimal con datos canónicos nuevos.

| target | Publicado GEO CAGR/dd | Nuevo |
|---|---|---|
| 8% | +4.21 / 28.3 | +4.21 / 28.3 ✓ |
| 10% | +5.18 / 34.2 | +5.17 / 34.2 ✓ |
| 12% | +6.11 / 39.7 | +6.11 / 39.7 ✓ |
| 15% | +7.43 / 47.2 | +7.43 / 47.2 ✓ |

Variante filtro SMA200 (target 12%): SPY Calmar **0.302** (pub 0.30), QQQ **0.32** (pub 0.32),
DIA 0.088 (pub 0.09), IWM 0.034 (pub 0.03) ✓ — la meseta y el patrón "el filtro ayuda en
índices tech-ponderados, daña en iguales" se confirman. Este runner nunca fue tocado por los
bugs del engine (loop causal propio + 8/8 tests anti-lookahead).

### E. Pilotos ronda 2 (método lab completo: hipótesis prerregistrada, selección congelada antes del test, CI pareado de bloques)

| Piloto | Referencia publicada | Réplica corregida | Δ CAGR / Δ dd | Decisiones (3 ventanas) |
|---|---|---|---|---|
| gc10x200_spy_deathcross | CAGR 26.0% / dd 6.4% | **8.84% / 19.05%** | −17.16 pp / +12.65 pp | inconclusa ×3 |
| dual_momentum_126 | CAGR 8.84% / dd 50.4% | 9.13% / 46.97% | +0.29 pp / −3.43 pp ✓ replica | inconclusa ×3 |
| dual_momentum_126_ampliado | (sin ref: universo distinto) | 5.17% / 61.59% | — | inconclusa ×3 |

**El colapso más importante de esta re-evaluación:** el gc10x200 SPY —"la única estrategia que
bate al SPY en las 3 ventanas", Calmar 4.08, n=24— era en gran parte un artefacto del
look-ahead de `death_cross` (P0-5) más el dd de frontera. Corregido: CAGR 8.84% / dd 19.05%,
Calmar ≈ 0.46, en línea con B&H. El dual_momentum_126 sí replica su publicación dentro del
libro nuevo (DFF sobre caja, spread de borrow, fees), pero ninguna variante supera al
benchmark pasivo con IC positivo → **ninguna califica para paper tracking**.

### F. Extras del lote A y lista "robusta"

| Spec | Publicado net/dd | Nuevo net/dd | Nota |
|---|---|---|---|
| golden_cross_200x50_in (= #3 en_cross) | +419.5 / 41.5 | +422.1 / **50.5** | dd MTM |
| rsi2_all4_sl3_tp6 (= #13 _all4_sl3_tp6, +183) | +182.7 / 23.5 | **+210.9** / **27.6** | el fix cambió el set de trades (+28 pp neto: re-entrada en barra de salida y orden de exits intra-bar) |
| rsi2_below_10_volsl3x | +26.8 / 12.0 | +36.1 / **17.2** | idem |

No reconstruibles con certeza desde los caches (requieren ficha según política del registry,
no se adivina — fue justo el bug P0-6): `3down_nofilter` (+140%; EOD_C.md reporta otra cifra
distinta +215% para dip_3down_nofilter) y `2down_above200` (+128%). Quedan **pendientes de
ficha** antes de cualquier reclasificación.

## 4. Veredicto consolidado

### Sobrevive a la corrección
1. **"Ninguna regla bate al B&H en CAGR absoluto"** (veredicto mining v6) — reforzado por las
   réplicas corregidas y por el colapso de los Calmar de supervivientes.
2. **Perfil dual_momentum lb=126**: W2 bate a B&H eq-peso en CAGR+dd; skip-month es parte del
   factor; resiste costes hasta 30 pb/lado. Evidencia retrospectiva consistente, pero
   **inconclusa** bajo criterio congelado → no apta para capital aún.
3. **vol_target**: meseta exacta + variante SMA200 defensiva en SPY/QQQ (Calmar ~0.30) —
   reproducida al decimal; el runner nunca estuvo contaminado.
4. 9/10 veredictos WF del top-10 son estables bajo el motor corregido.

### Colapsa o queda invalidado
1. **gc10x200_spy_deathcross como "reina"** (Calmar 4.08, bate las 3 ventanas): artefacto de
   look-ahead + dd mal medido. Corregido: ~0.46 Calmar, nivel B&H.
2. **Calmar 93–527 de las 126 supervivientes**: ahora todas ≤ 0.242 con dd MTM medio 58%.
3. **dip_2down_nosl_all4 ESTABLE** → DEGRADADA (W2 +18.3 < umbral).
4. **Fila #2 del leaderboard (proxy WilliamsR5)**: neto −17%, dd +10 pp — degradarla era la
   recomendación #10; ahora es empírico, no solo metodológico.
5. **"Portafolio 3-factores Calmar 0.29"**: construido sobre el componente gc con retorno
   ficticio (+135 pp según auditoría) y dd de frontera — **debe rehacerse desde cero**; no se
   re-ejecuta aquí (requiere curves diarias por componente; pendiente).

### Pendientes abiertos (bloqueantes siguientes)
- Migrar `bb_extra.py`/`bb_extra2.py` a dd MTM + engine unificado (P0-1 parcial).
- Fichas de `3down_nofilter` y `2down_above200` antes de reclasificarlas.
- Rehacer el portafolio multi-factor con componentes corregidos y holdout real (rec. #8).
- Test formal contra H0 (White Reality Check) si se quiere mantener alguna métrica de mining
  (P0-3); hoy la vía limpia es solo el flujo lab prerregistrado.
- Warm-up en walk-forward viejo (P1-1) o abandono del harness en favor del runner lab.

### Decisión de capital
**Sigue sin haber evidencia para asignar capital** — conclusión idéntica a la auditoría, pero
ahora sostenida por números corregidos y no solo por advertencias: ninguna estrategia tiene
ventaja prospectiva demostrada; el único camino calificado es prerregistro lab → observación
prospectiva tras congelar (ronda 3+ con `restore_history.py` en el servidor).

## 5. Reproducción

```sh
python3 update_data.py                      # refresh snapshot canónico + sync data/*.csv
python3 reevaluar.py                       # esta re-evaluación completa (~2 min)
python3 test_engine.py && python3 test_vol_target_dm.py \
  && python3 test_auditoria_p0.py \
  && python3 -m unittest discover -p 'test_lab*.py'
# réplica exacta de un piloto (ejemplo ronda congelada):
python3 -m lab.research research/pilots/dual_momentum_126.json \
  data/snapshots/f17f301e51ad1f3360f95808a22e5d1b843f28ad4b276c7bafc4387e1393efae \
  --state /ruta/persistente/lab
```

*Generado el 2026-12-05 sobre main=2705b4a, snapshot canónico `104029214aac…` (through
2026-12-04). Números crudos: `cache/reeval_2026-12-05.json`.*