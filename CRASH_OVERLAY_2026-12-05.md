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

## 3. Bootstrap de Calmar/dd (nueva herramienta del lab)

Se añadió `lab.diagnose.calmar_interval`: moving-block **pareado** (mismos bloques para ambas
series), reconstrucción completa de la curva de equity por draw, y cálculo de CAGR + dd MTM sobre
la trayectoria remuestreada. Reporta dos intervalos: exceso de Calmar (overlay − base) y reducción
de dd (base − overlay). Semilla 97531, block=21, 1000 draws. Convención declarada: piso de dd de
1e-4 para evitar división por cero en curvas planas.

### Resultados estadísticos

| Serie | Calmar excess CI | sig? | dd reduction CI (pp) | sig? |
|---|---|---|---|---|
| **Pasivo u10** | [-0.083, +0.494] | no | **[+0.64, +27.58]** | **SÍ** |
| gc10x200@SPY | [-0.112, +0.217] | no | [-3.55, +10.44] | no |
| Cutler RSI QQQ | [-0.356, +0.170] | no | [-4.78, +14.33] | no |
| rsi2_all4_sl3_tp6 | [-0.075, +0.132] | no | [-3.07, +7.38] | no |
| sma50_pullback_3down | [-0.343, +0.004] | no | [-2.99, +2.20] | no |
| gc10x200@QQQ | [-0.132, +0.155] | no | [-5.40, +14.42] | no |
| IBS buy02 exit08 | [-0.242, +0.241] | no | [-2.94, +15.32] | no |

## 4. Lectura honesta

### Lo que el bootstrap CONFIRMA
- **El overlay reduce el drawdown del pasivo u10 de forma estadísticamente significativa**: CI de
  reducción `[+0.64, +27.58] pp` excluye cero por abajo. El punto estimate (−25.9 pp) es real.
- Esto valida la intuición original como **gestor de riesgo** al menos para el benchmark pasivo.

### Lo que el bootstrap NO confirma
- **La mejora de Calmar del pasivo no es significativa**: CI `[-0.083, +0.494]` incluye cero. Aunque
  el punto estimate sube de 0.224 a 0.629, la incertidumbre remuestreada es demasiado alta para
  afirmarlo con confianza. La razón: el dd del pasivo está dominado por unos pocos episodios (GFC,
  2020), y el block bootstrap de 21 sesiones no preserva bien la estructura pico-valle de crashes
  extremos — subestima la varianza del dd.
- **Ninguna estrategia individual muestra reducción significativa de dd ni mejora de Calmar**: todos
  los CI incluyen cero. El overlay ayuda en el punto estimate pero no es probado estadísticamente
  para ninguna estrategia concreta.

### Por qué el Calmar no sale significativo aunque el dd sí
El Calmar es un **cociente** de dos quantities dependientes de trayectoria. Reducir el dd sin cambiar
el CAGR mejora el cociente en el punto estimate, pero la varianza remuestreada del Cociente es alta
porque el denominador (dd) tiene cola pesada. El bootstrap de dd solo (que sí es significativo) es
la evidencia más limpia; el de Calmar herda esa incertidumbre y la amplifica.

### El caso más fuerte: Cutler RSI3-10 QQQ
Point estimate impressive (dd 21.2% → 14.6%, Calmar +48%) pero **no significativo** estadísticamente.
Su Sharpe baja (0.67 → 0.61): el overlay introduce días planos que reducen volatilidad de retornos
pero también media; la relación retorno/ruido empeora levemente.

### El caso más débil: sma50_pullback_3down
Ya estaba ~90% en caja (dd 7.3%). El overlay no tiene nada que recortar: dd y CAGR idénticos, CI de
dd reduction `[-2.99, +2.20]` centrado en cero. Confirma que el filtro sólo aporta a estrategias con
exposición real al mercado.

## 5. Veredicto final

El overlay de estrés preregistrado tiene **evidencia estadística limitada pero real**:

1. ✅ **Reduce el drawdown del pasivo u10 de forma significativa** (CI excluye cero). Esto es lo más
   sólido que podemos afirmar: la intuición "salir en crisis" funciona como gestor de riesgo al
   menos para el benchmark.
2. ⚠️ **La mejora de Calmar no es significativa** ni para el pasivo ni para ninguna estrategia,
   aunque los point estimates son favorables. La incertidumbre del dd remuestreado impide afirmarlo.
3. ❌ **Ninguna estrategia individual se beneficia de forma estadísticamente medible.**
4. ❌ Estrategias cash-heavy no se benefician (no hay nada que recortar).

**Conclusión:** la intuición original tiene mérito *como gestor de riesgo para el pasivo*, pero no
como edge ni como mejora probada de Calmar para estrategias específicas. Antes de adoptarlo en
capital haría falta prueba prospectiva con regla congelada (2020–2026 ya fue observado) y
preferiblemente un bootstrap con block más largo o método específico de crashes (ej. stationary
bootstrap con cola pesada) para reducir la incertidumbre del dd.

## 6. Artefactos

- Script: `crash_overlay.py` (reutiliza maquinaria de `ranking_u10.py`)
- Nueva herramienta: `lab/diagnose.calmar_interval` (+ `_path_metrics`)
- Informe: `CRASH_OVERLAY_2026-12-05.md`
- Serie cruda: `cache/crash_overlay_2026-12-05.json`
- Indicadores de estrés subyacentes: `cache/stress_indicators_2026-12-05.json`

*Generado el 2026-12-05. Umbrales preregistrados por convención; ningún umbral fue elegido mirando
las crisis. Bootstrap pareado de bloques de 21 sesiones, 1000 remuestreos, semilla 97531.*
