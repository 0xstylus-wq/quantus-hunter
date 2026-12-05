# AUDITORÍA DEL DISEÑO — Generador de specs para mining masivo

**Fecha:** 2026-12-04 · **Auditor:** sub-agente quant (diseño del generador, no del engine)
**Archivos auditados:** `mine_specs.py`, `mine_run.py`, `mine_short.py`, `mine_run_short.py`, `mine_filter.py`
**Asumido correcto (no re-auditado):** `engine.py` (validado por 5 frentes previos)

---

## RESUMEN EJECUTIVO — hay HOLE MAYOR, el mining actual está contaminado

| # | Aspecto | Veredicto |
|---|---------|-----------|
| 1 | Espacio combinatorio (holes / ruido) | **HOLE MENOR** (cobertura sesgada a mean-reversion; holes de momentum y short) |
| 2 | Lookahead en el generador | **SOLIDO** (no hay lookahead), PERO con **HOLE MAYOR colateral**: specs semanticamente rotas |
| 3 | Runner short = espejo fiel del long | **HOLE MAYOR** (el mining short produjo **0 resultados útiles**) |
| 4 | Dedup por firma | **HOLE MENOR** (dedup correcto, pero nombres NO unívocos → rompe `mine_filter.py`) |
| 5 | Filtro estadístico (`mine_filter.py`) | **HOLE MAYOR** (DSR mal implementado; bootstrap no testa H0; falta White RC/SPA) |

### Los 3 bugs mayores que invalidan (o contaminan) la corrida actual

**BUG-1 (MAYOR): `mine_run.py` ejecuta las 53.504 specs `side='short'` como si fueran LONG.**
`mine_specs.py --side both` mete long + short en un solo `cache/mine_specs.json`. `mine_run.py` lo carga completo sin filtrar por `side`. Consecuencia:

- **42.240 specs `rsi_ob`** (querían *shortear* RSI>70..95) llevan `setup.kind='rsi_dip'` → el engine las corre como **RSI < 70 LONG**, que es verdadero ~58–98% de las velas según n y level. Generan miles de trades de ruido por spec, con retorno ≈ −comisiones. **Contaminan el espacio de búsqueda long**: cuando `mine_filter.py` ordene por performance, estas specs van a estar al fondo (bien), pero inflan `n_trials` y consumen ~28% del cómputo (~50 min de las 14 workers) en basura.
- **5.632 specs `highest_close`** llevan `setup.kind='lowest_close'` → corren como lowest-close long (otra estrategia, mal etiquetada).
- **5.632 specs `higher_closes`** sí tienen kind soportado y corren como *long momentum* — legítimas pero no son lo que el diseño pedía.

Net: de las 188.672 specs del mining "long", solo **135.168 son long legítimos**. Las otras 53.504 están mal.

**BUG-2 (MAYOR): el runner short dedicado (`mine_short.py`) tiene mismatch de kinds → 47.872/53.504 specs explotan con `ValueError`.**
`setups_short()` genera `rsi_ob` con `setup.kind='rsi_dip'` y `highest_close` con `setup.kind='lowest_close'`, pero `mine_short.setup_short_ok_at()` solo acepta los kinds `'higher_closes' | 'rsi_ob' | 'highest_close'`. Resultado verificado en `cache/mine_results_short.json`: **42.240 errores "setup short kind rsi_dip" + 5.632 "setup short kind lowest_close" = 89.5% de error**.

**BUG-3 (MAYOR): las 5.632 specs `higher_closes` que sí corren tienen el set de señales VACÍO por condición contradictoria.**
`mine_short.py:31`:
```python
return all(closes[i-j] > closes[i-j-1] for j in range(m)) and i >= m and closes[i-m] > closes[i-m+1]
```
La racha estricta implica `closes[i-m] < closes[i-m+1]` (cada término decrece hacia atrás), pero la condición extra exige lo contrario → **contradicción lógica, 0 señales siempre**. Verificado empíricamente en SPY: k=2..5 dan 0 señales con la versión de `mine_short` vs 1.965/1.053/546/280 con el espejo correcto (`closes[i-m] < closes[i-m+1]`, como hace el engine long en su línea 122). El log lo confirma: **5.632 specs OK-con-0-trades**.

**Conclusión del estado actual:** el mining short completo produjo **cero resultados útiles**, y el mining long está contaminado con ~53k specs rotas (ruido inerte, no falsos positivos — pero sí pérdida de cómputo e inflación de `n_trials`).

---

## 1. Espacio combinatorio — VEREDICTO: HOLE MENOR

### 1a. Sesgo fuerte a mean-reversion; momentum/tendencia casi ausente
Familias long generadas (sobre 135k legítimas):

| familia | specs | naturaleza |
|---|---|---|
| rsi_dip | 84.480 | mean-reversion |
| range_position (buy_below) | 16.896 | mean-reversion |
| lowest_close / gap_down | 7.040 c/u | mean-reversion |
| lower_closes | 5.632 | mean-reversion |
| close_below_sma | 4.224 | mean-reversion |
| **golden_cross** | **9.856** | **trend — la ÚNICA familia de momentum** |

Faltan combinaciones obvias para un objetivo "batir a SPY/QQQ":
- **Breakout / nuevos máximos como setup long**: `highest_close` existe en el engine pero solo se genera para short. Un Donchian/n-day-high breakout long es una de las familias más testeadas del literature (y la única con edge documentado en índices).
- **RSI momentum** (RSI>n sostenido >50/60 como entrada long) — simétrico al rsi_dip, no existe.
- **close_above_sma como setup** (simétrico a close_below_sma), canal de precio / cruce de EMAs.
- En short faltan espejos de: `range_position` con `sell_above` (el engine lo soporta — línea 109 de engine.py — pero el generador **nunca** emite `buy_below=False`; verificado: 16.896/16.896 son buy), gap_up, close_above_sma, death_cross como setup.

### 1b. Exits por tiempo+indicador combinados
`tp_sl_h` (TP + max_hold) sí existe y es la combinación más valiosa. Falta "max_hold O cruce de SMA" simultáneo — el engine no lo soporta como exit único, así que es un hole del *engine*, propagado al diseño. **Hole menor** documentar; no bloquea.

### 1c. Grilla de parámetros: razonable en su mayoría, con dos huecos
- RSI n=(2,3,4,7,14) y levels long (5..30): cubre el espacio Connors-ish. OK.
- Exits SMA n=(3,5,10,20,50), max_hold (1..60), TP (2..8): OK como primera pasada.
- **Hueco real en SL**: la grilla es pct∈{1,2,3,5}, vol14/atr14 mult∈{1,2,3}. El leaderboard histórico del proyecto usó SLs de 0.25–0.6% (ver `engine.sweep_missing_sl` default `(None,0.25,0.5,1,...)`). Los SLs chicos —donde suelen vivir las estrategias de mean-reversion intradía-like— **no se barren**. Para un mining orientado a "no fallar en el diseño", la grilla debería empezar en 0.25/0.4/0.5.
- Filtros: solo SMA 50/100/200 + None. Sin filtro de volatilidad/regimen por drawdown. Aceptable para v1, hole menor.

### 1d. Combinaciones imposibles / ruido generador
No hay combinaciones *imposibles* propiamente dichas (el runner tolera con errores), pero sí **specs semánticamente rotas** — ver BUG-1/2/3. Eso es el "ruido basura" del enunciado, y viene del mismatch de kinds entre `setups_short()` y los runners, no de combinaciones absurdas per se.

---

## 2. Lookahead en el generador — VEREDICTO: SOLIDO (sin lookahead) + HOLE MAYOR colateral

**No hay lookahead.** Verificado eje por eje:
- Todas las specs usan `entry='next_open'` (188.672/188.672; leverage 1 en todas). La decisión se toma con el cierre de la vela i y la entrada es el open de i+1. Correcto.
- Filtros SMA comparan `closes[i]` vs `sma(i)` (ventana que termina en i, dato disponible al cierre). OK.
- Exits: los cruces se evalúan con cierres pasados (`j-1`) y ejecutan en open de j — mismo patrón validado del engine. OK.
- `gap_down` usa `rows[i]['o']` vs `closes[i-1]`: dato disponible al cierre i, entrada i+1. OK.

**El HOLE MAYOR colateral** (no lookahead pero sí rotura semántica) es el BUG-1: el generador emite specs short con kinds de setup del long (`rsi_dip`, `lowest_close`) esperando que el runner las interprete al revés, y ningún componente valida la correspondencia `(side, fam) → kind soportado por el runner`. Un contrato explícito (tabla de validación en `build_specs` + assert en los runners) lo habría catcheado en segundos.

---

## 3. Runner short = espejo fiel del long — VEREDICTO: HOLE MAYOR

Lo que está BIN construido (espejo correcto):
- Filtro régimen invertido: exige `closes[i] < SMA(n)` para shortear (línea 67). Correcto.
- SL direccionado hacia arriba (`px_in*(1+v/100)`) con **gap-through pesimista en la dirección correcta**: fill en open si el open saltea por encima del stop (línea 98). Espejo exacto del long.
- PnL `px_in/exit − 1` (ganás cuando baja), comisión simétrica por lado, max_hold y OPEN-fallback idénticos al engine.

Lo que está ROTO:
1. **Mismatch de kinds** (BUG-2): 89.5% de las specs short explotan. El generador y el runner no comparten vocabulario de kinds.
2. **`higher_closes` con set vacío** (BUG-3): condición contradictoria `closes[i-m] > closes[i-m+1]` sobre una racha alcista estricta → 0 señales en los 4 ETFs y todos los k. El engine long tiene la comparación correcta (`<`, línea 122); el espejo la invirtió mal al copiar.
3. **Asimetría matemática menor a documentar**: `px_in/exit − 1` para shorts da pérdida acotada en (−100%, 0) y ganancia no acotada; la distribución de PnL short NO es el espejo puntual de la long (un short que pierde un 10% de subida rinde −9.09%). Es correcto como "retorno sobre capital invertido", pero al comparar long vs short por `ret_net` hay que tenerlo presente. No invalida nada.
4. **Cobertura**: el runner short no tiene exits `death_cross` ni setups de gap_up/IBS-alto (consecuencia del hole 1a).

**Corrección mínima para desbloquear el mining short:**
```python
# mine_specs.py — usar los kinds que el runner short entiende:
out.append(("rsi_ob", {"kind": "rsi_ob", "n": n, "level": level, "rsi_kind": kind}, ...))
out.append(("highest_close", {"kind": "highest_close", "n": n}, ...))

# mine_short.py línea 31 — espejo correcto del engine:
return all(closes[i-j] > closes[i-j-1] for j in range(m)) and i >= m and closes[i-m] < closes[i-m+1]
```
Más un assert de arranque en ambos runners: `set(spec['setup']['kind']) ⊆ kinds_soportados(runner)` y fail-fast por spec con reporte agregado (el runner actual traga el error por spec y sigue — bien para no abortar, pero el resumen final debería listar los kinds fallidos; hoy hay que abrir el JSON para enterarse).

---

## 4. Dedup por firma — VEREDICTO: HOLE MENOR

- **La dedup en sí es correcta**: la clave `(universe, filter, setup, exit, sl, side)` con `sort_keys=True` no tiene duplicados (verificado: 0 dups sobre 188.672). No quedan duplicados semánticos con nombres distintos *dentro* del archivo largo.
- **El problema son los NOMBRES**: el nombre se arma como `{side}:{stag}:{efam}:{filtro}:{SL|nosl}` — ni el parámetro del exit (n de la SMA, days del max_hold, tp_pct) ni el valor del SL entran. Resultado verificado: **5.400 nombres únicos para 188.672 specs**; 5.368 nombres tienen múltiples firmas distintas (ej.: `long:lc2:above_sma:nof:nosl` colisiona los 5 exits above_sma n=3..50).
- **Consecuencia real y grave para el pipeline**: `mine_filter.py:117` hace `specs_by_name = {sp["name"]: sp ...}` → en cada colisión queda la ÚLTIMA spec, así que el bootstrap de las top-200 se correría sobre **specs equivocadas** (casi con certeza). Esto rompe el paso 3 del filtro aunque los pasos 1–2 funcionen.
- Detalle menor: `mine_specs.json` y `mine_specs_short.json` comparten los mismos 5.400 nombres para las specs short → cualquier join por nombre entre archivos es ambiguo.

**Corrección:** incluir en el nombre todos los parámetros (`{side}:{stag}:{efam}{ex_params}:{filtro}:{sl_desc}`) o, más simple y robusto, **usar la firma hasheada como clave primaria** y guardar `name` solo como etiqueta legible. Y en `mine_filter.py`, joinear por firma, no por nombre.

---

## 5. Filtro estadístico (`mine_filter.py`) — VEREDICTO: HOLE MAYOR

El pipeline (filtro base → DSR → bootstrap) tiene la arquitectura correcta ("de barato a caro"), pero la implementación se desvía de la literatura que invoca en el docstring:

1. **DSR mal implementado** (`deflated_sharpe`, líneas 38–51):
   - El DSR real (Bailey & López de Prado 2014) es una **probabilidad** P(SR_true>0 | SR_obs, N, skew, kurtosis, T) vía la distribución del máximo bajo H0 con corrección por asimetría y curtosis. Acá se resta un escalar a un *proxy* — nunca se usa skew/kurtosis ni la duración de los trades.
   - Peor: se aplica sobre `calmar_proxy = ret_net/dd`, no sobre el Sharpe. Y el descuento es `e_max * 0.1` con el comentario "escala conservadora (varianza ~1/N por trial)" — **el factor 0.1 es arbitrario y sin fundamento**. Con N=188.672, E[max]≈4.58 → se restan solo 0.46 al Calmar; cualquier spec con ret/dd > 0.46 "pasa". Eso deja pasar muchísimo ruido: el umbral correcto para un máximo de ~N Sharps independientes sería del orden de 4–4.5 σ (y *más* alto todavía si las specs están correlacionadas, ver punto 3).
   - `n_trials = len(results)` incluye los 53k specs rotas → sesgo leve en la dirección conservadora, aceptable pero hay que corregir el conteo de todas formas.

2. **Bootstrap mal interpretado como test** (líneas 130–135): el IC 95% del bootstrap *alrededor del estimador observado* NO testa H0: SR=0. Que `boot_lo > 0` solo dice "el Sharpe estimado es positivo y estable a re-muestreo" — no corrige múltiples comparaciones ni remueve la posibilidad de que el edge sea un artefacto de la muestra. Para testear la nula hay que (a) bootstrap bajo H0 centrando los retornos (`rets − mean`) y calcular el p-value del Sharpe observado, o (b) usar el bloque como insumo de un White RC / SPA real.

3. **Faltan estándares:**
   - **White's Reality Check** — mencionado en el docstring pero NO implementado. Es exactamente la herramienta para "el mejor de N estrategias supera a un benchmark con corrección por data snooping".
   - **SPA test** (Anderson-Hansen / Hansen, superior al RC en potencia) — tampoco.
   - **Corrección por correlación entre specs**: las 188k specs comparten los mismos 4 activos y sus retornos están fuertemente correlacionados; E[max] bajo independencia subestima el umbral real. El stationary bootstrap de Politis-White (bloque aleatorio) dentro de un RC/SPA lo maneja naturalmente.
   - **Benchmark comparison**: el objetivo del usuario es "batir a SPY/QQQ" pero el filtro nunca compara contra la buy-and-hold ni contra un benchmark ajustado por riesgo; `bh` se calcula en el engine pero no se usa en el filtro.

4. **Menores:** block=5 fijo sin regla de Politis-White (sugiere ~n^(1/3); para n≈200 trades serían ~6 — aceptable); `dd<=60` y `n>=30` son umbrales duros arbitrarios (razonables como primera criba, documentarlos); el filtro base exige `ret_net>0` antes del DSR, lo que ya sesga la muestra (aceptable si se reporta).

**Corrección propuesta (ordenada por esfuerzo):**
1. Ya: filtrar por `side=='long'` y quitar specs con error/0 trades ANTES de contar trials.
2. Cambiar el ranking a Sharpe real por trade (los retornos están disponibles vía `run_trades_detailed`) en vez de Calmar-proxy, y aplicar DSR completo (con skew/kurtosis) o al menos un umbral tipo `E[max]` sin el 0.1 arbitrario.
3. Implementar **White Reality Check con stationary bootstrap** sobre los retornos diarios/trade-level del top-K: stats = Sharpe observado − Sharpe del benchmark, re-muestreando bajo H0 y tomando el max de las estrategias correlacionadas. Eso responde directamente "¿bate a SPY/QQQ sin snooping?".
4. Join por firma (hash), no por nombre.

---

## Checklist de correcciones prioritarias

| Prioridad | Archivo | Corrección |
|---|---|---|
| P0 | `mine_specs.py` | Kinds correctos para short (`rsi_ob`, `highest_close`) o mapeo explícito en el runner; validar `(side,fam)→kind` en build + assert fail-fast en runners |
| P0 | `mine_short.py:31` | `closes[i-m] < closes[i-m+1]` (espejo del engine, set no vacío) |
| P0 | `mine_run.py` | Filtrar `side=='long'` al cargar specs (o separar archivos por side en el generador) |
| P1 | `mine_specs.py` | Nombre con parámetros completos o clave = firma hasheada; `mine_filter.py` joinear por firma |
| P1 | `mine_filter.py` | DSR sobre Sharpe real sin el 0.1 arbitrario; bootstrap bajo H0 (p-value) en vez de IC>0 |
| P2 | `mine_specs.py` | Agregar familias momentum long (n-day high breakout, RSI>50 sostenido, close_above_sma), IBS sell_above y gap_up para short; SL chicos 0.25/0.4/0.5 en la grilla |
| P2 | `mine_filter.py` | White Reality Check / SPA con stationary bootstrap + comparación explícita contra SPY/QQQ buy-and-hold |

**No hace falta re-correr el mining long completo**: las 135.168 specs legítimas tienen resultados válidos; basta filtrar por `side=='long'` en el análisis. Sí hay que regenerar y re-correr el mining **short** (hoy 100% inútil) después de los fixes P0.
