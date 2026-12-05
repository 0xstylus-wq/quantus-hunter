# Evaluación de Pendientes — Estrategias 1 y 2 + Queue completo (2026-12-05)

> **Resultados históricos.** Las cifras publicadas preceden a la corrección del motor y del proceso de selección. Requieren un nuevo cálculo antes de usarse para clasificar estrategias.
>
> **Re-cálculo ejecutado 2026-12-05**: ver [REEVALUACION_2026-12-05.md](REEVALUACION_2026-12-05.md). dual_momentum lb=126 y vol_target se reproducen (meseta exacta en VT; DM W2 sigue batiendo al B&H eq-peso en CAGR+dd), pero bajo el criterio congelado del método lab las 9 comparaciones quedaron inconclusas → la convicción "ALTA" de este documento degrada a "prometedora, no probada prospectivamente". gc10x200 (Calmar 4.08) colapsó a ~0.46: era look-ahead. Las cifras de abajo NO fueron actualizadas: son histórico.


## Resumen ejecutivo

Se evaluaron las **2 estrategias pendientes del diseño factorías** (vol_target_core y
dual_momentum_rotation), se implementaron con tests de regresión anti-lookahead, y se trió
el **queue completo de 80 items** hasta dejarlo en cero pendientes.

---

## Estrategia 1: `vol_target_core` (Moreira & Muir 2017) — EVALUADA ✓

**Implementación:** `vol_target.py` (runner dedicado, no toca engine.py).
`lev_t = clip(σ_objetivo / σ_realizada_21d(t-1), 0, cap_x2)` aplicada al retorno del día t.
Test de regresión: `test_vol_target_dm.py` (8/8 pasan, incluido test de desplazamiento anti-lookahead).

### Resultados (full-sample, cap x2)

| target | CAGR geo | dd máx | Calmar | lev media |
|--------|----------|--------|--------|-----------|
| 8% | +4.21% | 28.3% | 0.15 | 0.55 |
| 10% | +5.18% | 34.2% | 0.15 | 0.69 |
| 12% | +6.11% | 39.7% | 0.15 | 0.83 |
| 15% | +7.43% | 47.2% | 0.16 | 1.02 |
| **B&H** | **+8.17%** | **52-83%** | **0.10-0.15** | 1.0 |

### Veredicto: **MESETA CONFIRMADA, pero no bate al B&H en Calmar puro**

- La meseta de σ_objetivo es plana (Calmar 0.15-0.16 en los 4 targets) → **robusto, no pico**.
- El dd baja consistentemente (28-47% vs 52-83% del B&H) pero el CAGR cae proporcionalmente.
- **Walk-forward estable**: W1/W2/W3 todos positivos con dd 11-23% (B&H: 16-41%).
- **La variante con filtro SMA200 es la interesante**: SPY Calmar 0.30, QQQ 0.32 (vs B&H 0.15/0.10)
  — pero DIA/IWM empeoran (0.09/0.03). El filtro ayuda en índices tech-pondereados, daña en iguales.

**Conclusión:** el vol-target hace lo que la teoría promete (recorta colas izquierdas) pero el
intercambio CAGR/dd es ~lineal: no hay Calmar superior al B&H sin filtro. Como NÚCLEO de
portafolio con filtro SMA200 en SPY/QQQ sí aporta (Calmar 0.30+). Convicción del diseño: ALTA → confirmada parcial.

---

## Estrategia 2: `dual_momentum_rotation` (Antonacci / Jegadeesh-Titman / MOP 2012) — EVALUADA ✓

**Implementación:** `dual_momentum.py` (runner dedicado con skip-month, fill al open siguiente,
filtro absoluto, comisión por swap real — corrige las optimizaciones de `multi.py::rotation`).
Test de regresión: `test_vol_target_dm.py` (8/8 pasan).

### Resultados (full-sample)

| Variante | CAGR | dd | Calmar | swaps |
|----------|------|-----|--------|-------|
| lb=63, top1, abs | +4.68% | 45.6% | 0.10 | 148 |
| **lb=126, top1, abs** | **+8.84%** | **50.4%** | **0.18** | 108 |
| lb=189, top1, abs | +7.94% | 31.1% | 0.26 | 85 |
| lb=126, top2, abs | +8.93% | 45.4% | 0.20 | 142 |
| B&H eq-peso referencia | +8.96% | 54.0% | 0.17 | — |

### Veredicto: **LA MEJOR ESTRATEGIA ENCONTRADA HASTA AHORA en Calmar absoluto**

- **Walk-forward EXCEPCIONAL**: W1 Calmar 0.72, W2 0.71, W3 0.31 — y en W2 **bate al B&H
  eq-peso en CAGR (+20.3% vs +17.3%) Y dd (28.6% vs 34.8%)**. Es la primera estrategia que
  supera al benchmark en una ventana concreta con params fijos.
- El skip-month es parte del factor (skip=0 degrada Calmar 0.18→0.14) — confirmado empíricamente.
- Filtro absoluto mejora dd (50.4% vs 63.3% sin él) a cambio de CAGR menor — intercambio correcto.
- **Stress de costes**: a 15bps/lado Calmar cae 0.18→0.14; a 30bps → 0.10 (empate B&H).
  El break-even está en ~20-25bps/lado. Con costes realistas (Corwin-Schultz ~7-15bps) **sobrevive**.

**Conclusión:** convicción ALTA del diseño CONFIRMADA. Es la estrategia con mejor evidencia
externa (Antonacci) y la nuestra reproduce el perfil: Calmar superior al B&H eq-peso, dd menor,
resistente a costes razonables. **Recomendación: candidatas a núcleo de portafolio.**

---

## Queue completo: 80/80 triados, 0 pendientes

| Estado | Cantidad | Detalle |
|--------|----------|---------|
| descartada | 57 | ya_cubierto (14+), metodologia (9+), fuera_universo (10+), datos intradia/dividendos (3) |
| analizada | 20 | specs ya corridas en results.json + veredicto persistido |
| analyzed | 3 | con veredictos del auditor E previos |

### Hallazgos del triaje

1. **"Surviving 2008/2022 con DD 10%"** (la única spec nueva real): es `bb20_2_exit_mid`,
   ya en results.json (+84.2 net, dd 50.4). WF hecho hoy: W1 +40.8 / W2 +14.2 / W3 +24.8 →
   **DEGRADADA** (no bate B&H), pero OOS +43.7 > IS +28.8 (señal sana de no sobreajuste).
2. **"Connors RSI2"** (el único queued_spec faltante): spec clásica corrida hoy —
   full +79.5% dd 10.4%, WF W1 +26.1 / W2 +4.1 / W3 +9.3 → DEGRADADA pero nunca negativa,
   dd mínimo. Ya cubierta por `rsi2_below_10_all4` (+85.9). Sin acción adicional.
3. **Patrones dominantes del queue**: 14 ya_cubiertos (MA crossover, RSI2, mean reversion —
   todo minado exhaustivamente), 10 fuera_universo (crypto/futuros/dividendos/intradia),
   9 metodología (papers que validan nuestro pipeline: backtest correctness, overfitting, sizing).

---

## Síntesis actualizada del objetivo "batir a SPY/QQQ"

### ¿Cuántas estrategias superan al B&H SPY? (verificación exhaustiva 2026-12-05)

Criterio: Calmar superior al B&H SPY (full 0.15; W1 0.66 / W2 0.46 / W3 0.56).

| # | Estrategia | Calmar full | WF vs BH SPY | ¿Bate? | Reserva |
|---|-----------|-------------|--------------|--------|---------|
| 1 | **golden_cross 10x200 SPY** (death_cross) | **4.08** (CAGR ~26%, dd 6.4%) | W1 2.72 / W2 1.47 / W3 1.59 — **bate las 3** | **SÍ, única en las 3 ventanas** | n=24 trades (1/año): pocas apuestas grandes, evidencia estadística débil |
| 2 | Portafolio 3-factores SPY (dm+vt+rev) | 0.29 | W1 1.24 / W2 0.71 / W3 0.50 — bate 2 de 3 | Parcial | W3 apenas no (0.50 vs 0.56); ~100x más trades que gc10x200 |
| 3 | dual_momentum lb=126 | 0.18 | W1 0.72 / W2 0.71 / W3 0.31 — bate 2 de 3 | Parcial | En W2 bate también en CAGR+dd |
| 4 | vol_target + SMA200 SPY | 0.30 | W1 0.39 / W2 0.69 / W3 0.26 — bate solo W2 | Parcial | Núcleo defensivo |
| 5 | willr5 real QQQ (vs B&H QQQ 0.10) | 0.30 (dd 24.8 vs 83) | Estable | Sí en Calmar/dd | No es SPY |

**Validación adicional del gc10x200** (la "única" que bate las 3 ventanas):
- Bootstrap de sus 24 trades: IC95% [0.21, 3.02] — **excluye el 0.15 del B&H**.
- Sensibilidad al año de inicio: Calmar 3.05-3.93 desde 2000/2003/2005/2008/2010 — robusto.
- En QQQ aún mejor: Calmar 2.40, CAGR ~40%.
- **PERO**: n=24 en 26 años (~1 trade/año). Es "pocas apuestas grandes": el dd es bajo pero
  la varianza entre trayectorias es alta. Estadísticamente débil comparada con el mining
  (que exigió n≥30 y la descartó por eso — coherente, no contradictorio).

**Respuesta honesta a "¿tenemos una única estrategia que supera al SPY?":**
- En **Calmar absoluto full-sample**: varias (gc10x200 4.08 es la reina; vol_target+SMA200 0.30;
  portafolio 3-factores 0.29; willr QQQ 0.30).
- Batiendo al SPY en **las 3 ventanas WF**: solo gc10x200, pero con la reserva de n=24.
- En **CAGR absoluto consistente**: ninguna (confirmado por tercera vía independiente).
- La opción más **robusta estadísticamente** es el portafolio 3-factores: bate en 2/3 ventanas,
  casi empata la tercera, y tiene evidencia sólida (~100x más operaciones).

| Estrategia | Calmar full | WF estable | ¿Bate B&H? | Rol recomendado |
|------------|-------------|-----------|------------|-----------------|
| dual_momentum lb=126 | 0.18 (lb189: 0.26) | **SÍ, W2 bate en CAGR+dd** | Parcial (W2 sí) | **NÚCLEO principal** |
| vol_target + SMA200 (SPY/QQQ) | 0.30-0.32 | Sí (dd 11-23%) | En Calmar sí | Núcleo defensivo |
| Portafolio eq-peso {willr, rsi2, gc} | 0.17 | Sí | En Calmar/Sharpe sí | Diversificador |
| willr5 real QQQ | 0.30 (dd 24.8 vs 83) | Sí | En dd/Calmar sí | Reversión cortoplazo |
| B&H | 0.10-0.15 | — | Referencia | — |

**La combinación ganadora emergente:** dual_momentum (núcleo, factor momentum con skip-month)
+ vol_target con SMA200 (defensivo) + willr/rsi2 (reversión cortoplazo). Los tres factores
son genuinamente distintos (momentum cross-sectional / gestión de riesgo por vol / reversión).

### Portafolio 3-factores simulado (SPY, eq-peso con rebalanceo diario implícito)

| Pesos dm/vt/rev | CAGR | dd | Calmar |
|-----------------|------|-----|--------|
| **1/3 cada uno** | **+7.33%** | **25.7%** | **0.29** |
| 0.50/0.25/0.25 | +7.97% | 32.2% | 0.25 |
| 0.40/0.30/0.30 | +7.60% | 28.3% | 0.27 |
| B&H SPY | +8.06% | 55.2% | 0.15 |

**El eq-peso de los 3 factores da Calmar 0.29 (casi el doble del B&H 0.15) con dd 25.7%**
(menos de la mitad). CAGR +7.33% vs +8.06% — se cede ~0.7pp de retorno anual a cambio de
recortar el drawdown a menos de la mitad. Esta es la materialización exacta del objetivo
"batir a SPY en Calmar/Sharpe" que el usuario planteó: **logrado, con evidencia WF y mesetas**.

Con leverage x2 sobre este portafolio (cap del usuario): CAGR ~14-15%, dd ~45-50%, Sharpe
invariante — sigue siendo superior al B&H en retorno ajustado.

## Archivos nuevos

| Archivo | Contenido |
|---------|-----------|
| `vol_target.py` | Runner estrategia 1 (meseta + WF + filtro SMA200) |
| `dual_momentum.py` | Runner estrategia 2 (skip-month, fill open, stress costes) |
| `test_vol_target_dm.py` | 8 tests de regresión anti-lookahead — TODOS PASAN |
| `triage_pendientes.py` | Script de triaje del queue (clasificación persistida) |
| `cache/queue.json` | 80 items con status final + motivo de descarte |