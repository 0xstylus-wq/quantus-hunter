# DISEÑO DE ESTRATEGIAS FACTORIALES — Atacando las grietas matemáticas de B&H

**Fecha:** 2026-12-04 · **Estado:** diseño teórico (sin implementar)
**Pipeline objetivo:** `engine.py` (specs declarativas OHLC diario, SPY/QQQ/DIA/IWM), `mine_short.py` (espejo short), extensión puntual de motor donde se indique.

---

## 0. Premisa: qué grieta exacta ataca cada diseño

De las auditorías (`SINTESIS_AUDITORIAS.md`, `WALKFORWARD_POSTFIX.md`, `SWEEP_PLATEAU.md`, `SWEEP_A.md`, `SWEEP_F.md`) sale un diagnóstico preciso:

1. **B&H no pierde por CAGR, pierde por drawdown.** En los 3 ventanales WF el geo-mean de B&H es +76.8% / +119.8% / +91.2%, pero con dd de 28.9% / 41.1% / 35.1%. Ninguna estrategia ha superado a B&H en CAGR consistente; el objetivo real es **Calmar/Sharpe superior**, no retorno absoluto.
2. **El valor empírico está en el control de dd, no en la señal.** El top-5 efectivo tiene N=1.95 (dos clústeres: beta-largo {golden_cross, bb2} y reversión-corta {cutler, willr5, dip}, ρ 0.39–0.47). La diversificación entre símbolos ya cortó el dd de ~50-60% a 18-24%.
3. **Cosas que YA se probaron y fallaron** (no repetir): vol-gating ingenuo sobre dips de RSI (rechazado 5/5 en SWEEP_F); SL% sobre la familia dip (destruye retornos, SWEEP_A); filtro SMA200 sobre los líderes dip (los daña OOS).
4. **Lo que sí es robusto:** rsi_dip level 10–20 sin SL; dip k∈{2,3} sin filtro ni SL; williams %R(5) con la fórmula real estable en las 3 ventanas (dd ≤15-19%); IBS buy<0.2 / exit>0.8 (+17-21% por ventana de 5 años); rsi2 tp_sl es la única familia donde la selección de parámetros walk-forward generaliza; el SL ayuda en la familia rsi2/tp_sl pero no en dips.

Los diseños siguientes cubren **huecos**: exposición gestionada por volatilidad, rotación cross-sectional (dual momentum), asimetría captura alcista/bajista vía short formal, estacionalidad/carry, y un overlay de diversificación que ya está validado indirectamente. Cada uno cita su fuente académica; ninguno inventa factores.

---

## Estrategia 1 — `vol_target_core`: núcleo con exposición gestionada por volatilidad realizada

**Factor teórico:** *Volatility-managed portfolios / low-vol anomaly.* La asignación óptima de riesgo varía inversamente con la volatilidad condicionada; el retorno ajustado por riesgo mejora al escalar exposición contra vol realizada reciente.
**Fuente:** Moreira & Muir (2017), "Volatility-Managed Portfolios", *Journal of Finance* 72(4). Complemento: Barroso & Santa-Clara (2015), "Risk Managed Portfolio Rotation", *JFE* 118 — gestión de momentum con vol histórica reduce dd y mejora Sharpe.

**Por qué ataca la grieta de B&H:** el dd de B&H (41% en W2) viene de mantener beta plena justo cuando la vol explota (2018, 2020, 2022). Moreira-Muir demuestra que escalar exposición ∝ 1/σ² recorta las colas izquierdas sin sacrificar proporcionalmente el CAGR — exactamente el intercambio Calmar que buscamos.

**Spec declarativa propuesta (motor base + extensión mínima):**
```json
{
  "name": "long:vol_target_core",
  "universe": ["SPY"],
  "filter": {"kind": "sma", "n": 200},
  "setup": {"kind": "never"},
  "entry": "same_close",
  "exit": {"kind": "max_hold", "days": 1},
  "sl": null,
  "leverage": 1.0
}
```
con **extensión de motor requerida**: `leverage` debe pasar de float estático a regla dinámica:
`lev_t = clip(σ_objetivo / σ_realizada_21d(t-1), 0.0, 2.0)`, aplicada al retorno del día t+1 (decisión con dato de t-1, sin lookahead). El setup `never` + max_hold=1 es el vehículo para "siempre invertido con peso variable"; la extensión se implementa como campo nuevo `"leverage_rule": {"target_vol_pct": 0.12, "est_window": 21, "cap": 2.0}` para no romper specs existentes.

**Hipótesis:** en ventanas con dd de B&H ≥35%, el escalado reduce el dd a la mitad o menos con caída de CAGR <40% → Calmar neto superior. En ventanas tranquilas (si las hay) puede quedar levemente por debajo: es aceptable, el objetivo es Calmar medio y peor-caso.

**Riesgos de overfitting:**
- El parámetro σ_objetivo (12%) es una elección; validar con meseta {8%, 10%, 12%, 15%} — si solo un punto funciona, descartar.
- La vol realizada tiene autocorrelación alta → la señal no es costosa de replicar, pero tampoco es "gratuita": probar también versión con EWMA λ=0.94 (RiskMetrics) como robustez.
- Moreira-Muir muestra que el resultado depende del activo; en índices de acciones funciona mejor que en bonos. Nuestro universo son 4 ETFs de equity → favorable, pero verificar por símbolo.

**Plan out-of-sample:** walk-forward estándar W1/W2/W3 con parámetros fijados **antes** (no seleccionados por ventana); métrica primaria Calmar y dd máximo; benchmark B&H mismo símbolo. Test adicional: sub-período 2009-2013 (rally post-crisis, donde el vol-target suele quedar atrás) para ver el coste de oportunidad real.

---

## Estrategia 2 — `dual_momentum_rotation`: rotación cross-sectional con momentum dual y filtro absoluto

**Factor teórico:** *Cross-sectional momentum + time-series momentum combinados* (rotación entre activos solo hacia los que tienen momentum relativo positivo Y momentum absoluto positivo).
**Fuente:** Antonacci (2014), *Dual Momentum Investing* (McGraw-Hill) — formulación práctica del "dual momentum" de Moskowitz-Ooi-Pedersen. Base académica: Jegadeesh & Titman (1993), "Returns to Buying Winners and Selling Losers", *Journal of Finance* 48(1); y Moskowitz, Ooi & Pedersen (2012), "Time Series Momentum", *JFE* 105.

**Por qué ataca la grieta de B&H:** B&H en un solo símbolo sufre el dd del régimen de ese símbolo. La rotación cross-sectional entre SPY/QQQ/DIA/IWM captura el liderazgo sectorial/estilo y, con el filtro absoluto (solo entrar si momentum 12m > 0), sale a efectivo cuando nada tiene tendencia — que es precisamente donde B&H acumula su dd más grande. Es la estrategia con mejor evidencia externa de reducción de dd sin castigar CAGR.

**Spec:** **requiere extensión de motor** — `engine.py` evalúa un símbolo por spec; no hay ranking cross-sectional. El vehículo existente es `multi.py::rotation()` (lookback/rebal/threshold), que ya implementa la mecánica pero fuera del formato declarativo. Extensión propuesta: nuevo campo `"universe_mode": "rotate"` con parámetros `{lookback_days: 126, skip_days: 5, rebal_every: 21, abs_filter_sma: 200}`; el runner calcula el ranking en cada fecha de rebalanceo y mantiene 1 símbolo (versión simple) o top-2 ponderado.

**Parámetros ancla (fijados por literatura, no por sweep):** lookback 6 meses con skip 1 mes (estándar Antonacci/Jegadeesh-Titman), rebalanceo mensual. **No barrer el lookback en muestra completa**: es la principal palanca de overfitting; si se valida una meseta {3m, 6m, 9m} basta.

**Hipótesis:** dd ≤20% en las 3 ventanas WF (el filtro absoluto evita QQQ/IWM durante sus crashes propios), CAGR dentro del 80-100% de B&H → Calmar claramente superior. Coste: ~12 rebalanceos/año con rotación → exige que el break-even de costes sea favorable; COSTS_D muestra break-even ~0.1-0.3%/side para finalistas, y una rotación mensual está en el límite — validar con 0.15% y 0.30% por side.

**Riesgos de overfitting:**
- Universo de solo 4 ETFs: la dispersión cross-sectional es baja (todos son equity US) → el ranking puede ser ruido. Mitigación: probar también universo ampliado (agregar XLK/XLF/etc.) como test de generalización del factor, no como spec final.
- Skip-month existe para evitar reversión de corto plazo; omitirlo degrada el resultado — es parte del factor, no un parámetro libre.

**Plan out-of-sample:** WF con los mismos 3 ventanales; además test de sensibilidad al universo (quitar IWM del ranking) y análisis de cuántas rotaciones ocurren por año (si <4/año en una ventana, la evidencia es anecdótica → descalificar esa variante).

---

## Estrategia 3 — `short_bear_overlay`: cortoplazo short espejo como cobertura del beta largo

**Factor teórico:** *Momentum en series temporales aplicado a posiciones cortas* + asimetría de captura: limitar la captura bajista manteniendo el núcleo largo.
**Fuente:** Moskowitz, Ooi & Pedersen (2012), "Time Series Momentum", *JFE* 105 — la evidencia de que el TSMOM funciona simétricamente en long y short; Daniel & Moskowitz (2016), "Momentum Crashes", *JFE* 120 — los crashes de momentum ocurren en reversiones bruscas, lo que motiva activar el short solo con confirmación de tendencia bajista establecida (no en mínimos locales).

**Por qué ataca la grieta de B&H:** ningún long-only puede reducir el dd por debajo del beta subyacente sin salir a efectivo. Un overlay short pequeño y condicional convierte parte del 41% de dd en pérdida acotada. La auditoría ya validó que `mine_short.py` corre el espejo; lo nuevo es la **combinación** como portafolio: núcleo long (Estrategia 1 o williams %R) + overlay short con peso fijo ≤0.3 y activación solo en tendencia bajista confirmada.

**Spec (runner `mine_short.py`, formato espejo del motor):**
```json
{
  "name": "short:bear_overlay",
  "universe": ["SPY"],
  "filter": {"kind": "sma", "n": 200},
  "setup": {"kind": "higher_closes", "k": 3},
  "entry": "next_open",
  "exit": {"kind": "below_sma", "n": 50},
  "sl": {"kind": "pct", "value": 0.08},
  "leverage": 0.3
}
```
Semántica del espejo (ya implementada en `mine_short.py`): short solo cuando close < SMA200; entrada tras 3 cierres consecutivos alcistas (rebote que falla = señal de que el repunte es correctivo); salida al perder SMA50 o SL 8%. El apalancamiento 0.3 se aplica post-hoc lineal como en el motor long.

**Hipótesis:** el overlay pierde dinero pequeño en ventanas alcistas (coste de seguro ~1-2%/año) y recorta ≥1/3 del dd en ventanas con crash; Calmar combinado núcleo+overlay > Calmar solo núcleo. Verificar que la correlación de retornos diarios long/short sea negativa o ~0 (si es positiva, el overlay no diversifica).

**Riesgos de overfitting:**
- El short sobre índices tiene drift negativo estructural: cualquier variante long-run perdedora debe evaluarse como póliza de seguro, no como estrategia independiente — la métrica correcta es Calmar del combo.
- k=3 y SMA50 son libres; fijar por meseta {2,3} × {SMA20 exit, SMA50 exit} y reportar todos los puntos (estilo SWEEP_PLATEAU), no solo el mejor.
- Daniel-Moskowitz advierte que momentum short sufre en rebotes V (2009, 2020): la entrada por `higher_closes` ya filtra parte del problema de entrar en mínimos; documentar explícitamente el comportamiento en marzo-2009 y mar-2020.

**Plan out-of-sample:** WF del overlay solo + simulación combo (suma ponderada de retornos diarios, sin rebalanceo intra-día). Métrica: dd máx del combo vs B&H; coste anual del seguro. Si el seguro cuesta >3%/año en promedio y no recorta dd ≥25%, descartar.

---

## Estrategia 4 — `ibsbear_reversion`: reversión cortoplazo con condición de régimen (núcleo probado + filtro de tendencia)

**Factor teórico:** *Reversión a la media condicionada* — las señales de sobreventa solo funcionan cuando el mercado NO está en pánico direccional; conditioning por distancia a la tendencia.
**Fuente:** Arkin & Bhojraj (2003), *Technical Analysis for Investors* (Wiley) — formalización del indicador IBS = (close−low)/(high−low); y para el conditioning por régimen, Lo & Mamaysky (2000), "Foundations of Technical Analysis", *Journal of Finance* 55(4) — fundamentos estadísticos de por qué las reglas de reversión tienen poder predictivo condicional.

**Por qué ataca la grieta:** las auditorías muestran que IBS buy<0.2/exit>0.8 es "plano pero estadísticamente sólido" (+17-21%/ventana) y williams %R(5) tiene dd ≤15-19% estable en 3 ventanas. La grieta residual: la familia dip sufre cuando el crash se prolonga (comprar sobreventa en tendencia bajista profunda). El conditioning "solo comprar IBS extremo si close > SMA200" convierte reversión ciega en reversión de régimen — y SWEEP_A ya mostró que el filtro SMA200 daña a los *líderes* dip sin filtro, por eso aquí se prueba como variante explícita con métrica Calmar (aceptamos algo menos CAGR si el dd baja).

**Spec declarativa (motor base, sin extensión):**
```json
{
  "name": "long:ibs_regime",
  "universe": ["SPY"],
  "filter": {"kind": "sma", "n": 200},
  "setup": {"kind": "range_position", "indicator": "IBS", "below": 0.15, "above": 0.80},
  "entry": "same_close",
  "exit": {"kind": "tp_sl", "take_profit_pct": null, "stop_loss_pct": null, "max_hold_days": 5},
  "sl": null,
  "leverage": 1.0
}
```
Nota de motor: si `range_position` solo soporta Williams %R y no IBS como indicador, la extensión es trivial (IBS es una transformación lineal del mismo rango) — marcar como chequeo pendiente al implementar; el formato declarativo ya tiene `range_position`.

**Variantes a minar (meseta pequeña, no sweep grande):** level {0.10, 0.15, 0.20} × max_hold {3, 5, 10}, sin SL (coherente con SWEEP_A: SL destruye la familia dip/reversión). Reportar los 9 puntos; exigir que ≥6 de 9 sean positivos en las 3 ventanas para considerar el factor real.

**Hipótesis:** dd ≤18% por ventana (el filtro SMA200 evita comprar sobreventa durante crashes profundos), CAGR ~igual o levemente menor que williams %R solo, Sharpe superior por menos días expuestos a drawdown prolongado.

**Riesgos de overfitting:**
- El umbral 0.15 vs 0.20 puede ser ruido: la meseta debe ser ancha; si el cliff está entre 0.15 y 0.20, es sobreajuste.
- Correlación alta con williams %R(5) (misma familia): no cuenta como factor nuevo para diversificación de portafolio — su valor aquí es robustez interna, no diversificación externa.

**Plan out-of-sample:** WF estándar; además split por año-calendario (2011-2013 vs 2014-2016 dentro de W1) para ver estabilidad intra-ventana; comparar contra la versión sin filtro SMA200 como ablation study obligatorio.

---

## Estrategia 5 — `rsi2_tp_sl_walk`: núcleo rsi2 con tp/sl y selección walk-forward estricta (benchmark metodológico)

**Factor teórico:** *Reversión cortoplazo con gestión de salida activa* — rsi(2) extremo captura el overbought/oversold de 1-3 días; la literatura de mean-reversion intradaria/diaria (Lo & Mamaysky 2000; también Pomrenke, "The Value of Mean Reversion" en *Quantitative Momentum* context) muestra que la salida gestionada (tp/sl) es lo que convierte la señal en retorno ajustado.
**Fuente:** Lo & Mamaysky (2000), *JFE* 55(4); Wilder (1978), *New Concepts in Technical Trading Systems* — origen del RSI y de los stops por ATR/vol.

**Por qué está aquí:** es la **única familia donde el walk-forward con selección de parámetros ya generalizó** (verificado en auditorías). Incluye este diseño no como apuesta nueva sino como ancla metodológica: si una extensión de motor (leverage_rule, universe_mode) se implementa, esta estrategia valida que el harness WF sigue reproduciendo el resultado conocido antes de confiar en las estrategias 1-2.

**Spec declarativa (motor base):**
```json
{
  "name": "long:rsi2_tp_sl",
  "universe": ["SPY"],
  "filter": null,
  "setup": {"kind": "rsi_dip", "n": 2, "level": 10},
  "entry": "next_open",
  "exit": {"kind": "tp_sl", "take_profit_pct": 0.03, "stop_loss_pct": 0.02, "max_hold_days": 5},
  "sl": null,
  "leverage": 1.0
}
```
(Meseta a confirmar por WF: tp {2%,3%} × sl {2%,3%} — la auditoría indica que esta familia tolera y agradece SL, a diferencia de dips.)

**Hipótesis:** reproduce el perfil conocido; dd bajo teens; sirve como control positivo del pipeline. Si deja de reproducirse tras cualquier cambio de engine, parar y auditar antes de seguir.

**Riesgos:** paréntesis — es la estrategia con más sweeps ya hechos sobre estos datos → riesgo de que su "walk-forward generalizable" sea parcialmente in-sample por selección previa de la familia. Mitigación: tratar su resultado WF como techo esperable, no como alpha nueva; no optimizar más aquí.

**Plan out-of-sample:** el propio WF de 3 ventanas es el plan; añadir re-ejecución con datos extendidos (2026 en adelante) cuando exista.

---

## Estrategia 6 — `seasonal_carry_tue`: estacionalidad táctica como overlay de calendario sobre el núcleo

**Factor teórico:** *Estacionalidad / calendar effects* — efectos de día de la semana y mes con sustento en microestructura (oferta de liquidez, flujos institucionales de fin de mes) más que en riesgo.
**Fuente:** Schmeling, Schrimpf & Todorov (2014), "Hedging Demand and Seasonality in Stock Index Futures", *JFE* 113 — demanda de hedging y primas estacionales; para Turnaround Tuesday específicamente: Arkin (1977) popularizó el efecto, pero la validación moderna con datos limpios aparece en los working papers de estacionalidad de índices (p.ej. Bouman & Jacobsen 2002 revisitan el Halloween Indicator, *JFE* — evidencia de que muchos efectos calendarios mueren al ajustar por transacciones; esto es una advertencia explícita para este diseño).

**Por qué ataca la grieta:** no ataca el dd directamente; ataca el CAGR del núcleo con exposición selectiva en tiempo. La idea: mantener el núcleo (Estrategia 1 o williams) pero **reducir exposición los días estructuralmente negativos** y aumentar-la en las ventanas estacionales positivas documentadas. Bouman-Jacobsen es la lección: solo sobreviven efectos que resisten costes de transacción → este diseño exige break-even ≥0.2%/side o se descarta.

**Spec:** **requiere extensión de motor** — campo `"calendar_overlay": {"reduce_days": ["mon"], "boost_months": [4,5,6,7,8,9,10], "scale_reduce": 0.5}` aplicado sobre `leverage_rule` (combinable con Estrategia 1: lev_final = lev_vol × factor_calendario). El vehículo de calendario ya existe en `multi.py::calendar_rule()` pero fuera del formato declarativo; la extensión lo trae dentro para poder minarlo junto al resto.

**Hipótesis:** el overlay "sell-in-May"-like (efecto negativo documentado en mayo/junio para equity) + evitar lunes reduce dd marginalmente y no degrada CAGR → Calmar igual o mejor. Honestamente: es el diseño con menor convicción académica de los seis; se incluye porque `calendar_rule()` ya existe y su validación es barata, con criterio de descarte explícito.

**Riesgos de overfitting:** altísimo — la literatura (Bouman & Jacobsen 2002) muestra que la mayoría de efectos calendarios desaparecen tras costes y ajustes por transacciones; además los efectos son inestables en el tiempo (se mueven o mueren con su descubrimiento). Mitigación: pre-registrar qué efecto se testea (uno solo, no barrer 12 meses × 7 días), exigir significancia bootstrap de la diferencia media diaria, y descartar si no resiste 0.2%/side.

**Plan out-of-sample:** WF + test de estabilidad del signo del efecto entre W1/W2/W3 (un efecto que cambia de signo por ventana es ruido). Si falla cualquiera, eliminar el overlay sin lamento.

---

## Estrategia 7 — `multi_asset_dd_budget`: portafolio con presupuesto de drawdown entre los dos clústeres probados

**Factor teórico:** *Diversificación de factores + control de riesgo por portafolio* — no una señal nueva sino la asignación óptima entre las dos familias ya validadas como independientes (beta-largo/trend vs reversión-corta, ρ 0.39-0.47), con re-balanceo que limita el dd agregado.
**Fuente:** Markowitz (1952), "Portfolio Selection", *Journal of Finance* 7(1) — base de la diversificación; para el control específico: Moreira & Muir (2017) ya citado, y Ang, Piper & Teo o la literatura de drawdown-constrained portfolio selection (p.ej. Chekhlov, Uryasev & Zabarankin 2005, "Portfolio Optimization with Drawdown Constraints", en *Quantitative Risk Management* — formulación directa de dd como restricción).

**Por qué ataca la grieta:** SWEEP_F ya demostró que diversificar entre símbolos corta el dd a 18-24%. Este diseño formaliza eso: cartera 50/50 entre (a) williams %R(5) o rsi_dip sin SL [clúster reversión] y (b) golden_cross/bb2 con death_cross exit [clúster trend], cada una con leverage que respete el cap x2, más overlay opcional de Estrategia 3. La métrica objetivo es dd ≤20% en las 3 ventanas con CAGR ≥75% del B&H correspondiente.

**Spec:** dos specs engine.py corriendo en paralelo (una por clúster) + runner de combinación simple (suma ponderada diaria de retornos, rebalanceo mensual a pesos fijos — sin optimización de covarianzas para no sobreajustar). Extensión requerida: ninguna nueva en el motor; solo un script de portafolio que consuma los dos CSVs de trades/curvas.

**Hipótesis:** dd ~15-20% estable en W1-W3 (la baja correlación hace que casi nunca ambas clústeres estén en drawdown a la vez); CAGR entre las dos estrategias componentes; Sharpe superior al mejor componente solo por el efecto de suavizado.

**Riesgos de overfitting:**
- Pesos 50/50 son una elección — validar meseta {40/60, 50/50, 60/40}; si la curva es plana, bien (robusto); si el pico es estrecho, mala señal.
- golden_cross tiene n≈2 trades/año y en W2 realizado fue negativo: el componente trend puede arrastrar. Mitigación: variante del clúster trend con bb2/k_exit=2 (meseta SWEEP_PLATEAU) como sustituto; reportar ambas versiones.

**Plan out-of-sample:** WF de cada componente por separado + simulación combo sobre las curvas diarias; test adicional bootstrap de bloques (block bootstrap 63 días) del dd del combo para dar intervalos, no solo punto estimates.

---

## Resumen y orden de implementación sugerido

| # | Estrategia | Factor | Fuente ancla | Motor | Convicción |
|---|-----------|--------|--------------|-------|------------|
| 1 | vol_target_core | Vol管理/exposición | Moreira & Muir 2017 (JF) | extensión leverage_rule | Alta |
| 2 | dual_momentum_rotation | Momentum cross+time series | Antonacci 2014; Jegadeesh-Titman 1993; MOP 2012 | extensión universe_mode=rotate | Alta |
| 3 | short_bear_overlay | TSMOM simétrico / seguro | Moskowitz-Ooi-Pedersen 2012 (JFE); Daniel-Moskowitz 2016 | mine_short.py + combo | Media-alta |
| 4 | ibsbear_reversion | Reversión condicionada a régimen | Lo & Mamaysky 2000 (JF) | base (+cheque IBS en range_position) | Media |
| 5 | rsi2_tp_sl_walk | Reversión cortoplazo + tp/sl | Lo & Mamaysky 2000; Wilder 1978 | base | Control positivo |
| 6 | seasonal_carry_tue | Estacionalidad | Schmeling et al. 2014 (JFE); Bouman-Jacobsen 2002 como advertencia | extensión calendar_overlay | Baja (descarte probable) |
| 7 | multi_asset_dd_budget | Diversificación dd-constrained | Markowitz 1952; Chekhlov-Uryasev-Zabarankin 2005 | combo de specs existentes | Alta |

**Orden recomendado:** 5 (validar harness) → 1 y 7 (mayor convicción, atacan dd directamente) → 4 (barato sobre infra existente) → 3 (overlay tras tener núcleo) → 2 (requiere más extensión; validar costes primero con COSTS_D) → 6 (solo si sobra tiempo, con criterio de descarte explícito).

**Reglas transversales anti-overfitting aplicadas a todas:**
1. Parámetros fijados por literatura o meseta ancha reportada entera (estilo SWEEP_PLATEAU), nunca el óptimo puntual.
2. Walk-forward W1/W2/W3 con métrica primaria Calmar y dd; CAGR secundario.
3. Costes: todo finalista pasa el stress de COSTS_D (break-even ≥0.15%/side al 0.30%).
4. Ablation study obligatorio contra la versión sin la pieza nueva (filtro, overlay, regla).
5. Nada se implementa hasta que el diseño esté revisado — este documento es solo teoría + specs propuestas.