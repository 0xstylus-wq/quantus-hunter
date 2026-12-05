# Auditoría estratégica y metodológica — `ingenieriainversa`

**Fecha:** 2026-12-05 · **Rol:** revisión de director de quant research (segunda línea / validación independiente)
**Alcance:** `hunting/` (pipeline cuantitativo), `research_ecllp/`, `voicebtn/`, `REPORTE_SCHERMAN.md`
**Método:** lectura de código + re-ejecución empírica sobre los datos y caches reales del proyecto. Ningún hallazgo se basa solo en documentación: cada uno tiene evidencia reproducible.

---

## 0. Veredicto ejecutivo

El proyecto tiene **infraestructura y honestidad intelectual por encima del promedio retail**, pero
**las conclusiones centrales no sostienen la evidencia que las respalda**. No porque el trabajo sea
descuidado —al contrario, hay auditorías internas de calidad— sino porque:

1. Hay **7 defectos P0** que invalidan métricas clave (drawdown, Sharpe deflactado, walk-forward,
   look-ahead en `death_cross`, join ambiguo en validación, fórmula PnL short).
2. Las auditorías internas **encontraron los problemas correctos pero no se corrigieron antes de publicar**.
3. La estrategia a nivel de portafolio carece de **holdout, benchmark ajustado por riesgo y gobernanza**.

**Consecuencia práctica:** la afirmación headline *"tenemos un portafolio que bate a B&H en Calmar/Sharpe"*
está construida sobre (a) un denominador —drawdown— mal medido, y (b) un componente —`gc20x100_death`— con
**+135pp de retorno ficticio por look-ahead**. Corregido eso, la ventaja desaparece o se invierte.
**No hay evidencia suficiente para asignar capital.**

Lo más grave no es un bug: es que el pipeline **premia sistemáticamente las estrategias que nunca realizan pérdidas**,
y que la validación profunda se ejecutó sobre especificaciones distintas a las seleccionadas.

---

## 1. Hallazgos P0 — invalidan conclusiones

### P0-1 · El drawdown se mide solo en los puntos de salida, no daily mark-to-market

`engine.py:248-251`:

```python
eq_g = eq_n = peak = 1.0; dd = 0.0
for t in trades:
    eq_g *= (1+t['gross']/100); eq_n *= (1+t['net']/100)
    peak = max(peak, eq_n); dd = max(dd, (peak-eq_n)/peak*100)
```

La curva de equity solo se actualiza **al cerrar cada trade**. Todo lo que ocurre dentro de una posición
—caídas del 40-60%— es invisible para la métrica.

**Evidencia empírica (re-ejecutada):** sobre la spec top de `cache/mine_filtered.json`
(`long:rsi14wiL30:tp_sl:nof:nosl`, reportada con **dd = 0.3%**):

| Símbolo | dd reportado (exit-only) | dd real intra-trade (MTM diario) |
|---|---|---|
| SPY | 0.3% | **52.19%** |
| QQQ | 0.3% | **64.69%** |
| DIA | 0.3% | **52.18%** |
| IWM | 0.3% | **43.28%** |

Trades concretos de esa misma spec:

```
SPY 2000-10-12 -> 2006-10-04  reason=TP  ret=+8.00%   MAE intra-trade = -42.35%
QQQ 2001-02-28 -> 2007-10-05  reason=TP  ret=+8.00%   MAE intra-trade = -60.04%
SPY 2008-01-18 -> 2011-04-27  reason=TP  ret=+8.00%   MAE intra-trade = -49.00%
```

**Impacto:** las 126 supervivientes tienen `calmar_proxy` entre **93 y 527**. Un Calmar de 527 es
matemáticamente posible solo porque el denominador está roto. El ranking completo del mining —y por tanto
la selección del portafolio final— está sobre una métrica inválida.

**Advertencia adicional:** `MINING_EXHAUSTIVO.md:59` presenta "dd 0-0.3% vs 52-83% del B&H" como
*evidencia de control de riesgo*. Esa es exactamente la artifact. Es la frase más peligrosa de todo el repo.

---

### P0-2 · El "Deflated Sharpe Ratio" no es un DSR; el filtro es un no-op

`mine_filter.py:38-51`:

```python
e_max = math.sqrt(2*lnN) - (math.log(math.log(lnN)) + math.log(4*math.pi))/(2*math.sqrt(2*lnN))
sr_deflated = sr_obs - e_max * 0.1   # escala conservadora (varianza ~1/N por trial)
return sr_deflated
```

Cuatro problemas independientes:

| Problema | Detalle |
|---|---|
| No es el DSR de Bailey & López de Prado | Falta la probabilidad P(SR_true>0), la varianza de Sharps entre ensayos, skewness y kurtosis. `sr_var` existe como parámetro pero **nunca se usa**. |
| Se aplica sobre Calmar-proxy, no sobre Sharpe | `rr = agg["ret_net"] / max(agg["dd"], 1)` (línea ~110). Corregir múltiples comparaciones sobre una métrica distinta a la declarada. |
| El factor `* 0.1` es arbitrario | Sin fundamento teórico. El comentario lo admite. |
| Umbral inoperante | Con N=75.360, E[max]≈4.38 → se restan **0.438**. Pero el filtro base ya exige `net>0` y `dd<=60`, así que todo superviviente tiene Calmar >> 0.44. |

**Evidencia empírica:** re-ejecuté la función con los inputs reales del proyecto:

```
N_trials=135168  E[max under H0]=4.51 sigma -> threshold restado = 0.451
             spec con calmar_proxy=0.50 -> dsr_adjusted=0.049  PASSES (>0)? True
```

Y sobre el cache real (`cache/mine_filtered.json`):

```
META: n_trials=135168, base_ok=75360, dsr_pos=500, bootstrap_tested=126, bootstrap_sig=126
calmar_proxy min/med/max: 93.34 / 108.91 / 526.80
dsr_adjusted > 0 count: 126 of 126      <- el filtro no descartó nada
bootstrap significativo: 126            <- idem
```

**El "filtro estadístico duro" anunciado en el README no filtra.** Los 500 y luego 126 supervivientes
pasaron por construcción, no por mérito.

---

### P0-3 · El bootstrap "significativo" no testa H0

`mine_filter.py:bootstrap_sharpe` calcula el IC 95% **alrededor del estimador observado** y declara
significancia si `boot_lo > 0`. Eso mide estabilidad del estimador, no evidencia contra la hipótesis nula.

Para testear H0: SR=0 hay que centrar los retornos (`rets - mean`) bajo la nula y calcular el p-value
del Sharpe observado — o usar White's Reality Check / SPA con stationary bootstrap (Politis-White).

Además `block=5` es fijo sin justificación, y se aplica sobre **retornos por trade** (no diarios), donde
la dependencia temporal no es la que asume el bloque. El propio código lo reconoce: el cap
`min(hi, 50.0)` existe porque "bloques móviles sobre series casi-constantes pueden dar Sharpe gigante".

**Consecuencia:** "126 bootstrap-significativas" no significa nada estadístico. Es 126 estrategias con
IC positivo alrededor de un estimador ya seleccionado in-sample.

---

### P0-4 · Sesgo de selección: se filtró en muestra completa y después se hizo walk-forward

Secuencia real del pipeline (`mine_filter.py` → `mine_validate.py`):

```
135.168 specs long
  └─ filtro base sobre FULL SAMPLE (n>=30, ret_net>0, dd<=60)   -> 75.360
     └─ DSR (no-op)                                              -> 500
        └─ bootstrap IC>0                                        -> 126
           └─ walk-forward W1/W2/W3 con params fijos            -> "125/126 ESTABLE"
```

El paso 1 usa **toda la historia 2000-2026** para elegir ganadoras. Después se corre walk-forward sobre
las ganadoras. Eso no es validación out-of-sample: es **confirmación de lo ya seleccionado**. El 99% de
las estrategias que habrían fallado en W1/W2 nunca llegan a evaluarse.

`mine_validate.py:82` lo hace explícito: `supervivientes = filt.get("supervivientes", [])[:top_n]`.

**Impacto:** el "125/126 ESTABLE" es esperable *a priori* por construcción de la muestra. No tiene poder
inferencial. La única defensa real (holdout nunca visto) no existe en el proyecto.

---

### P0-5 · Look-ahead en la salida `death_cross` (afecta al portafolio final)

`engine.py:213-216`:

```python
if ex['kind']=='death_cross' and j>e and None not in (...):
    if ind['sma_fast'][j] <= ind['sma_slow'][j] and ind['sma_fast'][j-1] > ind['sma_slow'][j-1]:
        exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
```

El cruce se detecta usando **el cierre de la vela j** (`ind[...][j]`), pero la ejecución se hace al
**open de esa misma vela j**. Eso es imposible: al open de j todavía no se sabe si el cruce ocurrió.

**Contraste con las salidas correctas del mismo archivo** (`engine.py:209-212`): `above_sma`/`below_sma`
usan `closes[j-1]` e `ind['sma_x'][j-1]` — dato disponible *antes* del open de j. Ese patrón es correcto.
`death_cross` rompe la convención que el propio archivo establece.

**Evidencia empírica (re-ejecutada sobre golden_cross 20x100 en SPY):**

```
exits=36 | filled at open[j] where crossover only knowable at close[j]: 36   <- TODOS
mean overstatement per trade: +0.755pp | max: +8.363pp
```

Impacto sobre el retorno acumulado de la estrategia:

| Versión | Retorno acumulado SPY |
|---|---|
| Con look-ahead (código actual) | **+455.2%** |
| Honesta (exit en open de j+1) | +319.4% |
| **Sobreestimación** | **+135.8pp** |

**Por qué esto es grave:** `gc20x100_death` es **componente del portafolio final recomendado**
(`SINTESIS_FINAL_MINING.md:63`). La métrica Calmar 0.17 vs B&H 0.10 que sostiene la conclusión headline
está construida sobre un componente con +135pp de retorno ficticio. El bug se propaga a `costs.py` y
`walkforward.py`, que replican el mismo patrón.

### P0-6 · La validación profunda corrió sobre las specs equivocadas (join por nombre ambiguo)

`mine_validate.py:87`:

```python
specs_by_name = {sp["name"]: sp for sp in json.load(open(.../mine_specs.json))}
...
spec = specs_by_name.get(r["name"])
```

Se joinea por **nombre**, pero hay solo **5.400 nombres únicos para 188.672 specs** (verificado). En un
diccionario, claves duplicadas → queda la **última** insertada, que arbitrariamente no es la spec real.

`mine_filter.py` **sí fue corregido** para joinear por firma md5 (`AUDITORIA_GENERADOR.md` lo exige como P1),
pero `mine_validate.py` **nunca recibió el fix**. Consecuencia verificada:

```
top-100 survivors with AMBIGUOUS name: 100 of 100
mine_validate.py would run walk-forward on the WRONG spec for 8/10 top survivors
```

**Impacto:** los veredictos **walk-forward "ESTABLE 125/126"** —la evidencia central de
`SINTESIS_FINAL_MINING.md` y `MINING_EXHAUSTIVO.md:44`— se calcularon sobre especificaciones distintas a
las que sobrevivieron. Esos números no describen ninguna estrategia real. El stress de costos del mismo
archivo (`cost_stress`) sufre el mismo defecto.

### P0-7 · Fórmula de PnL short incorrecta (sesgo a favor de shorts)

`mine_short.py:123`:

```python
gross = (px_in/exit_px - 1.0) * 100
```

La fórmula correcta para un short es `(px_in − exit_px)/px_in`. Verificado numéricamente:

| Movimiento | Fórmula del código | Correcta | Error |
|---|---|---|---|
| precio cae 20% (short gana) | **+25.00%** | +20.00% | +5.00pp (amplifica ganancia) |
| precio sube 20% (short pierde) | **−16.67%** | −20.00% | +3.33pp (comprime pérdida) |

El error es **siempre a favor del short**, en ambos sentidos. Las métricas del mining short están
infladas de forma sistemática.

**Matiz importante:** este sesgo iba *a favor* de los shorts, y aun así el proyecto los descartó
("0 estables"). Eso strengthens la conclusión de descarte — pero significa que las métricas reportadas
nunca fueron válidas, y cualquier re-intento de overlay short debe corregir la fórmula primero.

---

## 2. Hallazgos P1 — sesgan los resultados de forma material

### P1-0 · El número "500 supervivientes DSR" es un cap top-N, no un conteo de passes

`mine_filter.py` ordena por `calmar_proxy` y luego recorta `[:500]`:

```python
base_ok.sort(key=lambda r: -r["calmar_proxy"])
top_dsr = [r for r in base_ok if r["dsr_adjusted"] > 0][:500]
print(f"DSR ajustado > 0 (edge sobrevive correccion de multiples): {len(top_dsr)}")
```

El mensaje impreso dice "DSR ajustado > 0", pero el `[:500]` se aplica **después** del filtro, así que
el número reportado es simplemente "las 500 mejores por Calmar". Verificado: las supervivientes tienen
`calmar_proxy` mínimo 93.34 contra un umbral DSR de ~0.44 — o sea, **prácticamente todas las 75.360 del
filtro base pasan el DSR**, y el "500" es un límite arbitrario de cómputo, no un resultado estadístico.

**Impacto:** `MINING_EXHAUSTIVO.md:42` y `SINTESIS_FINAL_MINING.md:27` presentan "DSR ajustado > 0: 500"
como si fuera una criba estadística que redujo 75.360 → 500. En realidad la criba no hizo nada; el 500 es
un cap de performance. La documentación sugiere una rigorización que no ocurrió.

### P1-0b · El estimador de spreads Corwin-Schultz está roto (valores negativos)

`COSTS_D.md:13-16` reporta medianas de spread **negativas** para los cuatro ETFs:

| Símbolo | CS diario mediana |
|---|---|
| DIA | −0.007% |
| IWM | −0.009% |
| QQQ | −0.017% |
| SPY | −0.011% |

Un spread estimado **no puede ser negativo** — es una contradicción matemática que delata el estimador
mal especificado o mal aplicado. Además los `ventana/19` reportados (0.63-0.99%) son 30-100x superiores
a los spreads efectivos reales de SPY/QQQ (~1-2 bps = 0.01-0.02%).

**Impacto doble y contradictorio:** el modelo de costes está roto *y* a la vez es pesimista en magnitud.
Esto socava la conclusión "break-even ~0.15-0.3%/side" que se usa para descartar estrategias: si el
estimador de fricción no es confiable, los veredictos de supervivencia a costes tampoco lo son.

### P1-1 · Walk-forward sin warm-up: los filtros SMA están indefinidos en ~40% de cada ventana

`mine_validate.py:27`:

```python
slice_data = {k: [r for r in v if y0 <= int(r['date'][:4]) <= y1] for k, v in data.items()}
```

Se recorta la serie **sin datos previos**. Verificado empíricamente:

```
W1 slice length: 1258 bars; first date 2011-01-03
SMA200 definida desde índice 199 -> primeros 199 bars de W1 SIN filtro de tendencia
SMA200 @2011-06-01  full-data=94.5755   sliced(no warmup)=None
```

Y `engine.py:172` hace `continue` (salta la vela) cuando el filtro es `None`:

```python
if f and f['kind']=='sma' and (ind['sma_f'][i] is None or closes[i] <= ind['sma_f'][i]): continue
```

**Efecto:** toda spec con filtro SMA200 no opera los primeros ~200 bars de cada ventana (~40% de W1).
`WALKFORWARD_POSTFIX.md:13-17` documenta el caveat y lo califica "conservador", pero **no es conservador
ni sesgo-neutro**: elimina sistemáticamente las entradas de inicio de ventana, que son justamente donde
las estrategias de reversión capturan valor. Los números WF no son comparables entre specs con y sin filtro.

### P1-2 · No hay tasa libre de riesgo en ninguna métrica

Búsqueda exhaustiva: `grep -rn "risk_free\|rf\b"` sobre todo el repo → **cero resultados**.
`mine_filter.py:35` devuelve `m / math.sqrt(v)` — media sobre desvío, sin excedente.

Esto importa especialmente porque **muchas estrategias pasan la mayor parte del tiempo en efectivo**
(golden_cross opera ~1 vez por año). Sin rf:
- El Sharpe de una estrategia cash-heavy está inflado (su volatilidad es baja porque no está invertida).
- La comparación contra B&H (siempre invertido) es **aplesiana**: se compara retorno total vs retorno total.

Con rf ~4-5% en buena parte de la muestra, el excedente de las estrategias que están 90% en efectivo es
cercano a cero o negativo. **El Sharpe reportado (0.57 portafolio vs 0.48 B&H) no resiste este ajuste.**

### P1-3 · El universo destruye la validez de las conclusiones

Solo 4 ETFs: SPY, QQQ, DIA, IWM. Verificado en los datos:
- Correlación altísima entre sí (son todos equity US large/mid cap).
- **SPY y QQQ solapan ~85%** en composición; no son dos apuestas independientes.

Consecuencias:
1. El "N efectivo ~2" que reporta el propio proyecto (`SINTESIS_FINAL_MINING.md:101`) es generoso.
2. La **rotación cross-sectional** (dual momentum) sobre 4 activos altamente correlacionados tiene
   dispersión mínima → el ranking es mayormente ruido. `DISENO_FACTORIAS.md:69` lo advierte y propone
   ampliar el universo… que nunca se hizo.
3. Todo el ejercicio está en **régimen alcista secular 2000-2026** con 4 ganadores ya seleccionados por
   supervivencia. "Bate a B&H en Calmar" medido contra estos 4 activos es una afirmación débil por diseño.

### P1-4 · El portafolio final fue elegido con la muestra completa y sin holdout

`SINTESIS_FINAL_MINING.md:58-77`: el portafolio eq-peso {willr5, rsi2_tp6_sl3, gc20x100} se eligió de
**188.672 candidatos** usando resultados full-sample. No existe ninguna ventana de datos que no haya sido
usada para seleccionar componentes. El Calmar 0.17 vs 0.10 reportado es, en rigor, **in-sample**.

Además la composición es inconsistente con la tesis: `willr5` y `rsi2` son **ambos reversión cortoplazo**
(mismo clúster). El portafolio "3-factores" tiene 2 componentes del mismo factor + 1 de tendencia.
El propio documento cita ρ 0.39-0.47 entre clústeres — lo que confirma que no son 3 factores distintos.

### P1-5 · Leverage x2 aplicado post-hoc sin costes de financiación

`SINTESIS_FINAL_MINING.md:79-92` aplica leverage lineal y afirma "el Sharpe es invariante al leverage
lineal (correcto matemáticamente)". Es correcto **solo en el mundo frictionless**. Faltan:
- Coste de financiación del borrow (SOFR + spread) sobre la porción apalancada.
- Drag de rebalanceo (la exposición varía con el vol; re-balancear cuesta).
- Riesgo de margin call / liquidación en un dd del 62.9% reportado.

Con dd 62.9% y leverage x2, la trayectoria real puede tocar una liquidación antes de recuperar. El
análisis no lo modela. **La recomendación "QQQ x2 es la opción de mayor retorno ajustado" no es ejecutable.**

### P1-6 · El espacio de búsqueda está sesgado a mean-reversion

`AUDITORIA_GENERADOR.md:47-57` documenta: de 135k specs legítimas, **golden_cross (9.856) es la única
familia de momentum**. Faltan breakout Donchian/n-day-high (la familia con más edge documentado en índices),
RSI momentum sostenido, close_above_sma como setup.

Esto no es un detalle: significa que el mining **nunca tuvo oportunidad de encontrar** las familias que
la literatura dice que funcionan. La conclusión "no hay nada" está condicionada a un espacio pobre.

### P1-7 · Gobernanza: los bugs se documentaron pero no se corrigieron antes de publicar

`AUDITORIA_GENERADOR.md` (21:09 del 4-dic) identifica 3 bugs P0 y declara: *"el mining actual está
contaminado"*. Pero `SINTESIS_FINAL_MINING.md` (22:16, **una hora después**) presenta los mismos
resultados como válidos, con la tabla "188.672 specs → 126 supervivientes".

Verificado por timestamps de archivo:
```
AUDITORIA_GENERADOR.md      2026-12-04_21:09   <- dice "contaminado"
cache/mine_filtered.json    2026-12-04_22:07   <- regenerado, pero con el DSR roto
SINTESIS_FINAL_MINING.md    2026-12-04_22:16   <- publica los resultados
```

Se corrigieron los bugs de *plumbing* (kinds, firmas, side) pero **no los de métrica** (DSR, bootstrap,
drawdown). El informe final hereda la contaminación que su propia auditoría había señalado.

---

## 3. Hallazgos P2 — higiene y reproducibilidad

| # | Hallazgo | Evidencia |
|---|---|---|
| P2-1 | **Leaderboard muestra valores pre-fix ya sabidos falsos.** `WALKFORWARD_POSTFIX.md:108-110` dice que la fila #2 (+710) es el proxy `lowest_close`, no Williams %R real, y recomienda "degradar o renombrar". `LEADERBOARD.md` (posterior) sigue mostrándola. |
| P2-2 | **Benchmark B&H con offset arbitrario.** `engine.py:252`: `bh = (closes[-1]/max(closes[30],1)-1)*100`. Empieza en la vela 30, no en la fecha de inicio de la estrategia. Verificado: SPY bh=727.2% (desde 2000-02-15) vs 702.4% real desde 2000-01-03; QQQ 676.9% vs 723.8%. Sesgo pequeño pero inconsistente entre símbolos con distinta historia (IWM arranca 2000-05). |
| P2-3 | **Sharpe desde retornos por trade asume independencia y anualización correcta.** `mine_filter.py:26-35`. Con posiciones simultáneas o solapadas entre símbolos la independencia falla; la anualización vía `sqrt(trades_por_ano)` no se aplica de forma consistente. |
| P2-4 | **Sin pinning de dependencias ni CI.** No hay `requirements.txt` / `pyproject.toml`. Suite de tests: 213 líneas en 2 archivos (`test_engine.py`, `test_vol_target_dm.py`) sobre un pipeline de 40 scripts. Sin `.github/`. Python 3.14.8 sin fijar. |
| P2-5 | **Código perdido.** `REPORTE_SCHERMAN.md:4` cita `/tmp/opencode/scherman.py` como fuente del backtest. El archivo **ya no existe** (limpieza de /tmp). Un reporte con conclusiones cuantitativas cuyo código es irrecuperable no es auditable. |
| P2-6 | **TP se llena al nivel exacto sin gap-through.** `engine.py:207-208`. Verificado: 19/96 TP exits tienen open por encima del objetivo → el fill está *subestimado* (conservador a favor nuestro). Documentado en `SINTESIS_AUDITORIAS.md:51-52` como "asimetría, no bug". Aceptable, pero debe ser simétrico con el tratamiento del SL. |

---

## 4. Inconsistencias estratégicas (nivel portafolio / firma)

Estas no son bugs de código; son decisiones de estrategia que un director de quant rechazaría.

### 4.1 · Tres proyectos sin tesis conectada

| Proyecto | Tamaño | Naturaleza |
|---|---|---|
| `hunting/` | 371 MB | Backtesting de estrategias sobre ETFs |
| `research_ecllp/` | **16 GB** | Criptografía / ECDLP / formalización Lean 4 |
| `voicebtn/` | 403 MB | Herramienta personal de voz para OpenCode |

No existe ningún documento que articule por qué coexisten. Desde la óptica de asignación de capital y
capital humano: **16 GB y esfuerzo significativo en criptografía, sin deliverable accionable** (la propia
conclusión es "Bitcoin está seguro"), mientras el proyecto cuantitativo —el único con posible retorno—
tiene 4 defectos P0. La prioridad está invertida respecto al valor esperado.

### 4.2 · El mejor trabajo del repo está huérfano

`REPORTE_SCHERMAN.md` es, metodológicamente, **lo mejor hecho de todo el workspace**: test anti-curve-fitting
explícito (mejor SL elegido solo en 2008-2015 y aplicado a 2016-2026), barrido completo de parámetros
reportado entero (no solo el óptimo), sensibilidad a costes, split-sample temporal, y un veredicto honesto
que dice "esto no reproduce las cifras del video".

Ese rigor es exactamente lo que **falta** en `hunting/`. Pero está desconectado: código perdido, sin
integración con el pipeline, sin re-ejecución. La lección metodológica de Scherman (reportar la meseta
entera, test out-of-sample honesto) nunca se aplicó al mining de 188k specs.

### 4.3 · Métrica objetivo mal definida

El proyecto persigue "batir a SPY/QQQ" pero:
- Nunca define si el objetivo es CAGR, Sharpe, Calmar o retorno ajustado por riesgo **de forma única y previa**.
- Cambia de métrica según convenga: cuando no bate en CAGR, declara victoria en Calmar; y el Calmar está roto (P0-1).
- No especifica restricción de riesgo ex-ante (dd máximo tolerable, presupuesto de pérdida), que es lo primero
  que se fija en cualquier mandate institucional.

Sin objetivo pre-registrado, cualquier métrica puede declararse ganada post-hoc. Esto es **HARKing**
(hypothesizing after results are known) en forma pura.

### 4.4 · Ausencia de benchmark ajustado por riesgo y de test de snooping

El proyecto cita Bailey & López de Prado, Moreira & Muir, Jegadeesh-Titman — literatura correcta — pero
no implementa las herramientas estándar que esa literatura exige:
- White's Reality Check / SPA test (mencionados en el docstring, **nunca implementados**).
- Comparación explícita contra benchmark con corrección por data snooping.
- Deflated Sharpe real.

`AUDITORIA_GENERADOR.md:138-142` lo señala correctamente. No se corrigió.

---

## 5. Qué está bien (para no perderlo)

Crítico pero justo — esto es reutilizable y de calidad:

1. **Datos limpios.** Verifiqué la integridad de `data/*.csv`: OHLC crudo consistente, ajuste por dividendos
   correcto (yield implícito SPY 1.82%, DIA 2.21%, QQQ 0.66% — todos realistas), factor que solo cambia en
   fechas ex-dividendicio (~108 eventos trimestrales en SPY), **cero saltos de split**, un único gap
   (11-sep-2001, correcto). `engine.load_csv` aplica el factor a OHLC y usa adjclose como cierre: correcto.
2. **Sin lookahead en la mecánica de entrada.** Todas las specs usan `entry='next_open'`; decisión con
   cierre de i, ejecución en open de i+1. Verificado eje por eje.
3. **Gap-through pesimista en SL** (`engine.py:202-206`): si el open saltea el stop, ejecuta en el open. Correcto.
4. **Runner fiel al engine.** `mine_run.py` llama a `engine.run_strategy` en vez de reimplementar el loop. Decisión arquitectónica correcta que evita divergencias.
5. **Auditorías internas de calidad.** `AUDITORIA_GENERADOR.md` y `WALKFORWARD_POSTFIX.md` identifican los
   problemas correctos con evidencia. El fallo no fue detectarlos; fue no actuar.
6. **Diseño factorial con fuentes académicas** (`DISENO_FACTORIAS.md`) y reglas anti-overfitting declaradas
   (meseta en vez de pico, ablation obligatorio). El documento es mejor que su ejecución.

---

## 6. Recomendaciones priorizadas

### Antes de cualquier decisión de capital (bloqueantes)

| # | Acción | Criterio de éxito |
|---|---|---|
| 1 | **Reescribir el drawdown como MTM diario** sobre la curva de equity completa, no por trade. | Las 126 supervivientes deben pasar de Calmar 93-527 a valores plausibles (<2). Si el ranking cambia radicalmente, todo lo anterior es inválido. |
| 2 | **Corregir el look-ahead de `death_cross`** (`engine.py:213-216`): detectar con cierre de j, ejecutar en open de **j+1**, como ya hacen `above_sma`/`below_sma`. Propagar el fix a `costs.py` y `walkforward.py`. | golden_cross 20x100 debe caer de +455% a ~+319% en SPY. Re-evaluar el portafolio final sin el componente inflado. |
| 3 | **Corregir el join de `mine_validate.py:87`** para usar firma md5 (como ya hace `mine_filter.py`). | El walk-forward debe correr sobre la spec real de cada superviviente, no sobre la última colisión. |
| 4 | **Corregir la fórmula PnL short** (`mine_short.py:123`) a `(px_in − exit_px)/px_in`. | Las métricas short deben dejar de estar sesgadas a favor. |
| 5 | **Implementar DSR real** (probabilidad vía distribución del máx bajo H0, con skew/kurtosis y varianza entre ensayos) o descartar la métrica. | El filtro debe descartar la mayoría de las 75.360. Si no descarta nada, está roto. |
| 6 | **Bootstrap bajo H0** (centrar retornos) + White Reality Check con stationary bootstrap de Politis-White. | Debe existir un p-value contra "no hay edge". |
| 7 | **Reemplazar el estimador Corwin-Schultz** por spreads efectivos observados o benchmarks de mercado; los valores negativos actuales son inválidos. | El modelo de costes debe producir spreads positivos y realistas (~1-5 bps para SPY/QQQ). |
| 8 | **Reservar un holdout intocable** (p.ej. 2024-2026 nunca usado en selección) y re-evaluar el portafolio final una sola vez. | Si el Calmar cae al nivel del B&H, no hay alfa. |
| 9 | **Añadir tasa libre de riesgo** a toda métrica de retorno ajustado y recalcular la comparación vs B&H. | Las estrategias cash-heavy deben degradarse visiblemente. |

### Correcciones metodológicas (alta prioridad)

6. **Warm-up en walk-forward:** cargar historia desde 2000 y solo *evaluar* dentro de la ventana.
7. **Ampliar el universo** a ≥30-50 activos (o al menos sectorial: XLK/XLF/XLE…) antes de cualquier claim de rotación cross-sectional.
8. **Definir y pre-registrar la métrica objetivo única** con restricción de riesgo ex-ante, antes de minar más.
9. **Corregir el benchmark B&H** para que empiece en la fecha de inicio real de cada estrategia.
10. **Renombrar/degradar la fila #2 del leaderboard** (proxy `lowest_close`), como su propia auditoría exige.

### Higiene (media prioridad)

11. Pinning de dependencias + CI que corra los tests en cada commit.
12. Mover el código de Scherman al repo y re-ejecutarlo; aplicar su metodología (meseta entera, OOS honesto) al mining.
13. Reconsiderar la asignación entre los tres proyectos: hoy el esfuerzo está invertido respecto al valor esperado.

---

## 7. Conclusión

El proyecto **no es un mal proyecto**: es un buen proyecto con métricas rotas que contaminan todo lo
que construyen encima, y con un proceso de gobernanza que detectó los problemas y no los corrigió.

Tres frases resumen el riesgo:

1. *El pipeline selecciona estrategias por Calmar, pero mide drawdown solo al cerrar trades* — premia a quien nunca realiza pérdidas.
2. *La validación profunda corrió sobre las specs equivocadas* (join por nombre ambiguo) — los veredictos "ESTABLE 125/126" no describen ninguna estrategia real.
3. *El componente trend del portafolio final tiene +135pp de retorno ficticio por look-ahead* — la ventaja reportada es en gran parte un artefacto de timing.

La evidencia actual **no sostiene ninguna asignación de capital**. Lo cual, irónicamente, coincide con la
conclusión macro del propio proyecto ("ninguna regla bate al B&H en CAGR") — pero esa conclusión estaba
correcta **por accidente**, no por la evidencia presentada, que es parcialmente inválida.

**Acción inmediata recomendada:** congelar las conclusiones publicadas (`SINTESIS_FINAL_MINING.md`,
`LEADERBOARD.md`, `EVALUACION_PENDIENTES.md`) hasta re-ejecutar los puntos 1-8 de la sección 6.
El trabajo de datos y la arquitectura son sólidos; la capa de métricas y ejecución debe rehacerse.

**Nota sobre el valor real del proyecto:** lo más valioso no es el mining, sino `REPORTE_SCHERMAN.md`
(ya perdido en código) y las auditorías internas. El rigor metodológico existe en el repo — está
documentado — pero nunca se aplicó al pipeline principal.

---

*Auditoría basada en re-ejecución empírica sobre el código y los caches del proyecto. Los hallazgos P0-1 a
P0-7, P1-1, P1-2, P1-3 y P2-2 fueron verificados con ejecución directa (no por lectura de documentación).
Los P0-5, P0-6 y P0-7 provienen de una auditoría paralela del engine y fueron confirmados e independentizados
por esta revisión antes de integrarse.*
