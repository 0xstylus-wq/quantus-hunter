# SENSIBILIDAD A PARAMETROS — veredicto OFICIAL del auditor C (2026-12-04)

Informe completo: **SWEEP_PLATEAU.md** (escaneo de regiones contiguas, 1372 configs + mini-sweep cruce).
Script reproducible: sweep_plateau_deep.py | Datos: cache/sweep_plateau.json

## Veredictos definitivos por familia

| familia | veredicto | evidencia clave |
|---|---|---|
| rsi2+cutler (17) | **MESETA ROBUSTA** | tp_sl 100% positivo en todos los niveles (+68..+190 med); region level{15,20} sin SL: c=48, 100% pos, min +9.7 |
| dip (12) | **MESETA ROBUSTA condicional a sin-SL** | k{2,3}·filt none·sin SL: c=32, 100% pos, med +151.9; OOS elegible sigue 100% (+39.5). EL SL es el acantilado (con SL cae a med +3.8) |
| williams (3) | **MESETA ROBUSTA (la mas fuerte)** | 36/36 positivos, min +27.8; periodo y umbral apenas importan; trend=False domina (+254 vs +101) |
| bollinger (5) | **MESETA en k_exit=2** | region c=12, 100% pos, min +83.5; la variante viral meseta = bb20_2_trend_exit_upper (+407.6); exit-mid son escalon inferior (+84/+68), no picos |
| cruce (1) | **MESETA con matiz beta** | mini-sweep 12/12 positivo (med +398.7); el punto 50x200 tiene vecinos mejores; parte del retorno es beta alcista long-only |

## Correccion a mi sintesis provisional

Mi primer analisis (criterio '>50% del top') clasifico rsi y dip como 'PICOS'. El escaneo de REGIONES
CONTIGUAS del auditor C muestra que eran mesetas con estructura: los perdedores de rsi se concentran en
above_sma+SL (61/66), no en la familia entera. Leccion metodologica: el criterio de pico debe mirar
vecindad contigua, no proporcion del maximo global.

## Claims de SWEEP_A post-fix

Se sostienen direccionalmente: meseta k{2,3} sin SL sigue 100% positiva en OOS elegible; el SL% sigue
destruyendo rentabilidad; filt=none domina a sma200 (+151.9 vs +83.8). Ningun claim se invierte.

## Implicacion para las candidatas

- willr5_90_exit_sma5: familia mas fuerte del pipeline (36/36) — maxima confianza anti-overfitting.
- dip_2down_nosl_all4: la 'nosl' es estructural — NUNCA agregarle SL (acantilado medido).
- rsi2 TP/SL x2: dentro de la meseta tp_sl 100% positiva — validas.
- bb20_2_trend_exit_upper: variante viral que ES meseta (no pico) — pero WF DEGRADADA en W3 (+19.8).
