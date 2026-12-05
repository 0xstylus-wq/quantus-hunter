# Mining Exhaustivo — Reporte Final (2026-12-04)

> **Resultados históricos.** Las cifras publicadas preceden a la corrección del motor y del proceso de selección. Requieren un nuevo cálculo antes de usarse para clasificar estrategias.


## Resumen ejecutivo

Se minaron **188.672 specs** (135.168 long + 53.504 short) sobre SPY/QQQ/DIA/IWM con el
engine validado por 5 auditorías previas. Pipeline: generador combinatorio → runner paralelo
fiel al engine → filtro estadístico duro (DSR + bootstrap de bloques) → walk-forward + costos.

**Conclusión central (tercera confirmación independiente):** en régimen alcista secular,
ninguna regla sistemática bate al B&H en retorno absoluto. El valor está en el control de dd,
en no operar estrategias colapsadas, y en la diversificación trend+reversión.

---

## 1. Espacio explorado (mine_specs.py)

| Eje | Valores |
|-----|---------|
| Setups long | lower_closes(2-5), rsi_dip(n×kind×level: 60 combos), lowest_close, range_position/IBS, gap_down, close_below_sma, golden_cross |
| Setups short | higher_closes, rsi sobrecompra (mirror), highest_close (mirror) |
| Filtros | none, SMA50, SMA100, SMA200 |
| Exits | above/below_sma(3-50), max_hold(1-60d), tp_sl(2-8% ± hold 10/20/30), death_cross |
| SL | none, pct(1-5%), vol14(1-3x), atr14(1-3x) |

Dedup por firma hasheada (md5 de universe+filter+setup+exit+sl+side): 188.672 únicas.

## 2. Bugs encontrados y corregidos (auditoría del generador)

| Bug | Severidad | Fix |
|-----|-----------|-----|
| mine_specs.json mezcló long+short; runner long corrió 53k specs short como long (rsi_ob→RSI<70 = ruido) | P0 | Filtro por side en mine_filter.py; re-run con firma hasheada |
| Mismatch de kinds: generador short emitía rsi_dip/lowest_close, runner esperaba rsi_ob/highest_close → 47.872 errores | P0 | Mapeo de kinds en setup_short_ok_at + need_rsi ampliado |
| higher_closes short con condición contradictoria (`closes[i-m] > closes[i-m+1]`) → set vacío, n=0 siempre | P0 | Eliminado el extra; ahora 3.802+ trades (espejo fiel del engine) |
| Nombres no unívocos (5.400 nombres para 188k specs) → join por nombre daba specs equivocadas en bootstrap | P1 | Firma md5 guardada en mine_run.py; join por firma exacta |
| Specs degeneradas: tp_sl sin max_hold con retornos constantes (std=0) → Sharpe infinito | P1 | Descarte de std~0 y <5 valores únicos en el bootstrap |

## 3. Resultados LONG

```
135.168 specs long legítimas
  └─ filtro base (n≥30, net>0, dd≤60):     75.360 pasan
     └─ DSR ajustado > 0:                  500
        └─ bootstrap significativo:        126
           └─ walk-forward ESTABLE:       125/126
```

**Perfil de las supervivientes:** TODAS son `tp_sl` (take-profit fijo) sin max_hold,
casi exclusivamente mean-reversion (rsi_dip 78, range_position 28, lowest_close 13,
lower_closes 6, gap_down 1). Proporción de trades que salen por TP: ≥94% en todas.

**La prueba definitiva:** la top (`rsi14wiL30 tp_sl 8% sin filter`) da:

| Ventana | Estrategia | B&H geo |
|---------|-----------|---------|
| W1 (2011-15) | +54.8% | +76.8% |
| W2 (2016-20) | +43.4% | +119.8% |
| W3 (2021-26) | +42.5% | +91.2% |

**Estable pero SIEMPRE por debajo del B&H.** El dd es menor (0-0.3% vs 52-83% del B&H),
pero el retorno absoluto es inferior en las tres ventanas. Es control de riesgo, no alfa.

## 4. Resultados SHORT

```
53.504 specs short
  └─ con edge net>0 dd≤60:    5.097
     └─ walk-forward ESTABLE (3 ventanas >0): 0 reales
```

De las 2.000 mejores por Calmar, solo 1 "estable" (`rsiOB3wiL80 below_sma F100`) con
+0.9% idéntico en las tres ventanas — ruido puro, no edge.

**Conclusión:** shortear sobrecompra en régimen alcista secular es estructuralmente perdedor.
El valor de los shorts sería como **overlay de cobertura** (short_bear_overlay del diseño
factorías #3), no como estrategia standalone.

## 5. Validación paralela fiel al engine

- Runner long: `mine_run.py` llama a `engine.run_strategy()` — validado 200/200 idéntico
  al secuencial (fork + initializer que carga data desde disco).
- Runner short: `mine_run_short.py` → `mine_short.run_short_strategy()` — validado 50/50.
- Join por firma md5 verificado: spec reconstruida reproduce el agg exacto (+170.63 = +170.63).

## 6. Implicaciones para el diseño final

1. **No hay estrategia rule-based que bata al B&H en CAGR** — confirmado por tercera vía
   independiente (leaderboard web, auditorías multi-agente, mining exhaustivo de 188k specs).
2. **El objetivo realista es Calmar/Sharpe superior**, no CAGR absoluto: el portafolio
   eq-peso top-5 dio +975% con dd 25.2% (auditor D) vs B&H dd 52-83%.
3. **La diversificación genuina es trend+reversión** (ρ 0.39-0.47 entre clusters):
   beta-largo {golden, bb2} + reversión-corta {cutler, willr5, dip}.
4. **Los shorts solo tienen sentido como overlay de cobertura**, evaluado por el agente
   de diseño factorías (estrategia #3: short_bear_overlay, MOP 2012 / Daniel-Moskowitz 2016).
5. **Leverage x2** sobre la estrategia de menor dd del portafolio es la palanca matemática
   para mejorar retorno ajustado sin cambiar la mecánica.

## Archivos generados

| Archivo | Contenido |
|---------|-----------|
| `cache/mine_specs.json` | 188.672 specs (long+short) con firma |
| `cache/mine_results.json` | Resultados long (con firma hasheada) |
| `cache/mine_results_short.json` | Resultados short |
| `cache/mine_filtered.json` | 126 supervivientes bootstrap-significativas |
| `cache/mine_validated.json` | 125 ESTABLES post walk-forward+costos |
| `cache/mine_short_filtered.json` | 5.097 shorts con edge net>0 |
| `AUDITORIA_GENERADOR.md` | Informe del auditor de diseño (bugs P0/P1) |
| `DISENO_FACTORIAS.md` | 7 estrategias factoriales teóricas (agente researcher) |

## Scripts del pipeline

```bash
python3 mine_specs.py                    # genera el espacio combinatorio
python3 mine_run.py --workers 14         # corre long (~32 min)
python3 mine_run_short.py --workers 6    # corre short (~20 min)
python3 mine_filter.py                   # filtro estadístico duro (DSR+bootstrap)
python3 mine_validate.py --top 126       # walk-forward + stress de costos
```