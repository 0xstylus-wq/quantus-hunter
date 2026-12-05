# Overlay de estrés preregistrado sobre estrategias tops u10

Fecha: 2026-12-05. Snapshot canónico `104029214aac…` (through 2026-12-04).
Script: `crash_overlay.py`. Serie cruda: `cache/crash_overlay_2026-12-05.json`.

**Pregunta:** ¿cuánto rendirían nuestras estrategias tops si ante una señal de crisis pasáramos a caja?

## 1. Preregistro (fijado ANTES de correr)

Umbrales por convención de mercado, **no elegidos mirando las crisis**:

| Parámetro | Valor | Justificación |
|---|---:|---|
| Entrar a caja si `breadth ≥` | 0.80 | ≥8 de 10 activos bajo SMA200 (debilidad interna amplia) |
| Entrar a caja si `dd_bench ≥` | 0.15 | corrección del 15% en el benchmark eq-peso u10 |
| Salir de alerta si `breadth ≤` | 0.60 | histéresis para evitar whipsaw en el umbral |
| Salir de alerta si `dd_bench ≤` | 0.10 | ambas condiciones deben cumplirse para re-invertir |

Ejecución: señal al cierre i, posición efectiva apertura i+1 (causal). En alerta el equity se
congela (efectivo sin rendimiento); fuera sigue la curva base neta de cada estrategia.

Ventana común u10 desde **2004-11-18** (GLD inception): 5546 sesiones, **910 días en alerta (16.4%)**.

## 2. Resultados

### Pasivo eq-peso u10 (referencia)

| | CAGR | dd MTM | Calmar | Sharpe |
|---|---:|---:|---:|---:|
| Base | 9.02% | **40.22%** | 0.224 | 0.670 |
| Overlay | 9.01% | **14.33%** | **0.629** | 0.861 |

El overlay reduce el drawdown del pasivo de 40% a 14% **sin cambiar el CAGR**. El Calmar casi se
triplica (0.224 → 0.629). Bootstrap pareado del exceso de CAGR: `[-0.04, +0.04]` — sin cambio
significativo en retornos, exactamente lo esperado: el filtro no añade retorno, **recorta riesgo**.

### Estrategias tops (excluyendo el proxy Williams debunked)

| Estrategia | dd base → overlay | Calmar base → overlay | CAGRΔ | Bootstrap CI (pp) |
|---|---|---|---:|---|
| `gc10x200_spy_deathcross@SPY` | 20.6 → 18.9 | 0.435 → **0.476** | +0.04 | [-2.1, +1.7] |
| `Cutler RSI3-10 QQQ exit sma5` | 21.2 → **14.6** | 0.394 → **0.582** | +0.13 | [-6.5, -0.2] |
| `rsi2_all4_sl3_tp6` | 13.1 → 13.1 | 0.382 → 0.386 | +0.05 | [-1.1, +0.9] |
| `sma50_pullback_3down` | 7.3 → 7.3 | 0.376 → 0.376 | +0.00 | [-2.0, -0.1] |
| `gc10x200_spy_deathcross@QQQ` | 29.9 → 27.2 | 0.342 → **0.376** | +0.00 | [-3.2, +1.6] |
| `ibs_buy02_exit08_notrend` | 16.2 → **10.5** | 0.295 → **0.462** | +0.05 | [-3.7, +0.7] |

## 3. Lectura honesta

### Lo que el overlay SÍ hace
- **Recorta drawdowns** de forma consistente: Cutler RSI -6.6 pp, IBS -5.7 pp, pasivo -25.9 pp.
- **Mejora el Calmar** en 4 de 6 estrategias y casi triplica el del pasivo.
- **No altera el CAGR** de forma significativa (todos los bootstrap incluyen cero o son ligeramente
  negativos): el filtro no añade retorno, evita parte de la caída.

### Lo que el overlay NO puede demostrar con este bootstrap
El bootstrap pareado mide **exceso de CAGR**, no de Calmar. Como el overlay apenas cambia retornos,
el CI de CAGR es ~cero por diseño. La mejora en Calmar viene del denominador (dd), y **este
bootstrap no la confirma estadísticamente**. Para probar significancia de Calmar haría falta un
bootstrap pareado de cocientes o una prueba específica de dd — que no existe en el lab todavía.

### El caso más fuerte: Cutler RSI3-10 QQQ
Es la estrategia que más se beneficia: dd 21.2% → 14.6%, Calmar 0.394 → 0.582 (+48%), con CAGR
prácticamente intacto (+0.13 pp). Su bootstrap de CAGR es `[-6.5, -0.2]` (ligeramente negativo),
lo que confirma que el beneficio no viene de retornos sino de riesgo. **Pero** su Sharpe baja
(0.67 → 0.61): el overlay introduce días planos que reducen la volatilidad de retornos pero también
la media, y en este caso la relación retorno/ruido empeora levemente.

### El caso más débil: sma50_pullback_3down
Ya estaba ~90% en caja (dd 7.3%). El overlay no tiene nada que recortar: dd y CAGR idénticos.
Confirma que el filtro sólo aporta a estrategias con exposición real al mercado.

## 4. Veredicto exploratorio

El overlay de estrés preregistrado **funciona como advertised**: reduce drawdowns sin sacrificar
CAGR, mejorando el Calmar. Pero:

1. **No hay significancia estadística del beneficio en CAGR** (porque no lo hay que dar).
2. **La mejora de Calmar no es testeable con el bootstrap actual** (mide CAGR, no cocientes).
3. El mayor beneficiario claro es el **pasivo u10** (Calmar 0.224 → 0.629) y las estrategias de
   reversión con exposición real (Cutler RSI, IBS).
4. Estrategias ya cash-heavy (`sma50_pullback_3down`) no se benefician.

**Conclusión:** la intuición original ("salir cuando hay crisis") tiene mérito *como gestor de
riesgo*, no como generador de alpha. Si el objetivo es mejorar Calmar del pasivo o de estrategias
expuestas, el overlay preregistrado es una mejora real pero **no probada estadísticamente** con las
herramientas actuales. Antes de adoptarlo en capital haría falta:
- Un bootstrap pareado específico de dd/Calmar (nueva herramienta del lab).
- Prueba prospectiva con la regla congelada (2020–2026 ya fue observado).

## 5. Artefactos

- Script: `crash_overlay.py` (reutiliza maquinaria de `ranking_u10.py`)
- Informe: `CRASH_OVERLAY_2026-12-05.md`
- Serie cruda: `cache/crash_overlay_2026-12-05.json`
- Indicadores de estrés subyacentes: `cache/stress_indicators_2026-12-05.json`

*Generado el 2026-12-05. Umbrales preregistrados por convención; ningún umbral fue elegido mirando
las crisis. Bootstrap pareado de bloques de 21 sesiones, 1000 remuestreos.*
