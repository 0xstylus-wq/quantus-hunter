# Investigación de dual_momentum_126_ampliado

Snapshot y reglas en spec.json. Ronda 2.

Extensión a diez ETFs: CAGR 5.17%, caída 61.59%. La referencia publicada corresponde a cuatro ETFs. La comparación directa se entrega en el piloto dual_momentum_126.

El libro remunera efectivo a DFF previo y cobra DFF + 100 pb sobre deuda. Las cifras publicadas pueden usar otra ejecución, otra curva de riesgo o efectivo sin remunerar.

| Ventana | Cartera | CAGR neto | Caída máxima | Fills |
|---|---|---:|---:|---:|
| 2011-01-03 | candidate | 9.79% | 32.33% | 47 |
| 2011-01-03 | original | -5.00% | 33.08% | 67 |
| 2011-01-03 | passive | 7.41% | 10.52% | 10 |
| 2011-01-03 | risk | 11.11% | 21.25% | 12580 |
| 2016-01-04 | candidate | 16.37% | 21.15% | 53 |
| 2016-01-04 | original | 14.93% | 28.56% | 57 |
| 2016-01-04 | passive | 12.44% | 24.55% | 10 |
| 2016-01-04 | risk | 18.50% | 27.27% | 12590 |
| 2021-01-04 | candidate | 7.86% | 32.53% | 39 |
| 2021-01-04 | original | 4.07% | 36.09% | 57 |
| 2021-01-04 | passive | 7.44% | 25.59% | 10 |
| 2021-01-04 | risk | 6.24% | 35.33% | 14880 |

## 2011-01-03 a 2015-12-31

**inconclusa**. IC pareado del exceso de CAGR [-8.79%, 17.47%]. Predicción cumplida: True. Objetivo de volatilidad estimado en entrenamiento: 25.25%.

Por unidad inicial: nocturno +0.5711, intradiario +0.0506, interés +0.0000, financiación 0.0000, comisiones 0.0279. Exposición media 100.0%. Mayor tiempo bajo máximo: 574 ruedas. Cinco mejores episodios: +0.5565.

Operaciones, contribución por ETF y por año en results.json.

## 2016-01-04 a 2020-12-31

**inconclusa**. IC pareado del exceso de CAGR [-9.51%, 19.75%]. Predicción cumplida: True. Objetivo de volatilidad estimado en entrenamiento: 22.21%.

Por unidad inicial: nocturno +1.3942, intradiario -0.2306, interés +0.0000, financiación 0.0000, comisiones 0.0305. Exposición media 100.0%. Mayor tiempo bajo máximo: 313 ruedas. Cinco mejores episodios: +1.2649.

Operaciones, contribución por ETF y por año en results.json.

## 2021-01-04 a 2026-12-04

**inconclusa**. IC pareado del exceso de CAGR [-11.40%, 14.30%]. Predicción cumplida: True. Objetivo de volatilidad estimado en entrenamiento: 21.15%.

Por unidad inicial: nocturno +1.3321, intradiario -0.7596, interés +0.0141, financiación 0.0000, comisiones 0.0232. Exposición media 92.9%. Mayor tiempo bajo máximo: 516 ruedas. Cinco mejores episodios: +0.8189.

Operaciones, contribución por ETF y por año en results.json.

Estas ventanas son retrospectivas. La observación prospectiva comienza después de congelar el método aprobado.
