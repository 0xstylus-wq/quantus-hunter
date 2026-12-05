# Indicadores de estrés causales sobre u10 — estudio exploratorio

Fecha: 2026-12-05. Snapshot canónico `104029214aac…` (through 2026-12-04).
Script: `stress_exploratorio.py`. Serie cruda: `cache/stress_indicators_2026-12-05.json`.

**Propósito:** diagnóstico honesto ANTES de construir cualquier regla de salida. No se optimizan
umbrales mirando las crisis; se usan umbrales predefinidos por convención de mercado y se reporta
lag (cuánto tarde confirma) y falsos positivos (días en alerta fuera de episodio).

## 1. Indicadores construidos (todos causales, señal al cierre i → ejecutable apertura i+1)

| Indicador | Qué mide | Rango observado |
|---|---|---|
| `dd` | Drawdown MTM del benchmark eq-peso u10 desde su máximo | 0 – 40.2% |
| `vol21` | Volatilidad realizada 21 sesiones anualizada del benchmark | hasta 66.1% |
| `breadth` | Fracción de los 10 activos bajo su SMA200 | 0 – 100% |
| `corr` | Correlación media pairwise 63d entre los 10 activos | 0.13 – **0.68** |

## 2. Hallazgo negativo importante: la correlación cross-asset NO sirve en u10

La correlación media de los 10 activos **nunca alcanza 0.85** (máximo histórico 0.68, media 0.33).
Razón: el universo incluye bonos (IEF/TLT) y oro (GLD), que se **des correlationan** de la renta
variable en stress — justo lo contrario de lo que hace subir la correlación. Por tanto:

> Un filtro de "correlación alta = crisis" está pensado para carteras *solo de renta variable*
> (donde todo cae a la vez). Sobre u10 diversificado es señal muerta. Descartado.

Esto ya valida parte de la intuición original pero con una corrección: el "mercado sobreapalancado"
no se ve en la correlación del u10, sino en el drawdown/vol/amplitud del componente de renta variable.

## 3. Lag y falsos positivos por indicador (umbrales predefinidos)

### Drawdown del benchmark (`dd`)
| Umbral | GFC 2008-09 | Pandemia 2020 | Tasas 2022 | Falsos positivos previos* |
|---|---|---|---|---|
| ≥10% | alerta 2008-09-15, 824 días | 2020-03-09, 416 d | 2022-02-23, 372 d | 58–510 |
| ≥15% | 2008-09-15, 495 d | 2020-03-12, 225 d | 2022-05-06, 206 d | 3–292 |
| ≥20% | 2008-10-02, 296 d | 2020-03-16, 73 d | 2022-06-13, 66 d | 0–230 |

\* Días sobre umbral ANTES del inicio del episodio (ruido). Con umbral 20% el GFC tiene 0 falsos
previos pero confirma ~1 semana después de que empezara la caída profunda; los episodios menores
(Euro 2011, Q4 2018) nunca alcanzan 20% y sólo se "detectan" por arrastre del dd acumulado.

**Lectura:** el drawdown es el indicador más limpio (pocos falsos positivos con umbral alto), pero
es **tardo**: confirma cuando ya cayó 15-20%. Su valor no es predecir la crisis, sino *no vender en
el mínimo* — porque el dd se mantiene alto durante meses, da tiempo a salir antes de que empeore.

### Volatilidad realizada (`vol21`)
| Umbral | GFC | Pandemia 2020 | Tasas 2022 | Falsos positivos previos |
|---|---|---|---|---|
| ≥15% | 2008-09-15, 1129 d | 2020-02-27, 574 d | 2022-01-31, 412 d | 230–947 |
| ≥20% | 2008-09-18, 491 d | 2020-03-02, 244 d | 2022-03-16, 179 d | 51–363 |

**Lectura:** la vol confirma **más temprano** que el dd (la volatilidad sube antes de que el precio
termine de caer), pero genera muchos más falsos positivos: se queda en alerta cientos de días fuera
de crisis. Útil como señal temprana, ruidosa como disparador único.

### Amplitud bajo SMA200 (`breadth`)
| Umbral | GFC | Pandemia 2020 | Tasas 2022 | Falsos positivos previos |
|---|---|---|---|---|
| ≥70% | 2008-09-15, 650 d | 2020-03-09, 302 d | 2022-01-20, 281 d | 96–465 |
| ≥80% | 2008-09-15, 359 d | 2020-03-18, 220 d | 2022-01-21, 217 d | 18–160 |

**Lectura:** la amplitud es la señal **más temprana y equilibrada**: con umbral 80% confirma poco
después de que empiece el daño y tiene relativamente pocos falsos positivos (18-160 días). Es la
mejor candidata como disparador principal si se construyera una regla.

## 4. Estado actual (2026-12-04)

| Indicador | Valor | ¿En alerta? |
|---|---:|---|
| dd benchmark | 8.3% | no (bajo 10%) |
| vol21 | 29.7% | **sí** (>20%) |
| breadth bajo SMA200 | 80% | **sí** (=80%) |
| corr media | 44% | no (señal muerta) |

El mercado está hoy en alerta de vol y amplitud pero sin drawdown profundo. Esto es exactamente el
tipo de divergencia que un filtro único resolvería mal: ¿es turbulencia previa a una crisis o ruido?
Ningún indicador lo sabe en el momento.

## 5. Conclusión exploratoria (sin estrategia todavía)

1. **La correlación cross-asset queda descartada** para u10 (señal muerta por la diversificación).
2. **Drawdown** es el más limpio pero tardío; sirve como confirmación, no como predicción.
3. **Volatilidad** es temprana pero ruidosa (muchos falsos positivos).
4. **Amplitud bajo SMA200** es la mejor relación temprano/falsos-positivos; candidata a disparador.
5. Ningún indicador "predice" la crisis: todos confirman cuando ya empezó. El valor real de un
   filtro de estrés no es adivinar el pico, sino **evitar vender en el mínimo y reducir exposición
   durante meses**, lo cual sí puede mejorar el Calmar si se preregistra con umbrales fijos.

**Siguiente paso natural (si se quiere avanzar):** construir un overlay causal sobre una estrategia
base (p.ej. pasivo u10) que pase a caja cuando `breadth ≥ 0.8` O `dd ≥ 0.15`, con umbral de salida
por histéresis, y evaluarlo con bootstrap pareado vs la base sin filtro. Pero eso ya es una regla:
requiere preregistro y congelación antes de mirar resultados.

*Generado el 2026-12-05. Umbrales predefinidos por convención; ningún umbral fue elegido mirando
las crisis.*
