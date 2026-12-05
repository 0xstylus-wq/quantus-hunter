# Quantus Hunter

> **Resultados históricos.** Las cifras publicadas preceden a la corrección del motor y del proceso de selección. Requieren un nuevo cálculo antes de usarse para clasificar estrategias.


Pipeline automatizado de caza, backtest y auditoría de estrategias de trading sobre ETFs US (SPY/QQQ/DIA/IWM), con mining exhaustivo de ~189k especificaciones y validación estadística dura.

## Ejecutar el laboratorio de Qwen

El flujo versionado, los comandos y las convenciones de datos y riesgo están en [QWEN.md](QWEN.md).

## Qué hace

1. **Descubrimiento** (`discover.py`): scrapea fuentes web (Reddit, arXiv, HN, YouTube, Substack) buscando estrategias, sin API keys.
2. **Specs declarativas** → `engine.py`: motor único de backtest (fuente de verdad validada por 5 auditorías independientes), con gap-through fills pesimistas, RSI Wilder/Cutler, golden/death cross, IBS, Williams %R, Bollinger, tp/sl/max_hold.
3. **Mining exhaustivo** (`mine_specs.py` + `mine_run.py`): 188.672 specs combinatorias (long + short separados), runner paralelo fiel al engine.
4. **Filtro estadístico duro** (`mine_filter.py`): Deflated Sharpe Ratio + bootstrap de bloques móviles — corrección de múltiples comparaciones para 189k ensayos.
5. **Validación profunda** (`mine_validate.py`): walk-forward rodante (W1/W2/W3) + stress de costos realista.
6. **Estrategias factoriales** (`vol_target.py`, `dual_momentum.py`): Moreira & Muir (2017) y Antonacci/Jegadeesh-Titman/MOP (2012), con tests anti-lookahead.
7. **Reportes**: leaderboard HTML/MD, auditorías por frentes, síntesis integradas.

## Resultados principales (ver `SINTESIS_FINAL_MINING.md` y `EVALUACION_PENDIENTES.md`)

- **Ninguna regla bate al B&H en CAGR absoluto** de forma consistente (3 confirmaciones independientes).
- En **Calmar/Sharpe sí hay ganadores**: portafolio 3-factores {dual_momentum, vol_target+SMA200, reversión willr/rsi2} da Calmar 0.29 vs B&H SPY 0.15 con dd 25.7% vs 55.2%.
- `golden_cross 10x200` es la reina en Calmar (4.08) pero con n=24 trades (evidencia débil).
- Shorts standalone: descartados (0 estables en walk-forward de 53k specs).

## Estructura

```
engine.py          # motor de backtest (fuente unica, auditado)
mine_specs.py      # generador combinatorio del espacio de estrategias
mine_run.py        # runner paralelo long (fiel al engine)
mine_short.py      # runner short espejo (semantica invertida validada)
mine_filter.py     # filtro estadistico: DSR + bootstrap de bloques
mine_validate.py   # walk-forward + stress de costos
vol_target.py      # estrategia 1 factorias: vol-targeting (Moreira-Muir)
dual_momentum.py   # estrategia 2 factorias: rotacion dual momentum (Antonacci)
multi.py           # rotacion/calendario/overnight (motores auxiliares)
catalog.py         # catalogo de estrategias web (specs ejecutables)
discover.py        # descubrimiento web multi-fuente
update_data.py     # actualizador de datos Yahoo (warm-up + period1/period2)
test_engine.py     # suite de regresion del engine (6 casos)
test_vol_target_dm.py  # tests anti-lookahead de las factoriales (8 casos)
data/              # OHLC diario CSV (Yahoo, publico)
cache/             # resultados, queue, auditorias (parcial; los grandes son regenerables)
*.md               # documentacion: leaderboard, auditorias, sintesis, disenos
vendor/            # x-tweet-fetcher (terceros, con su .git ignorado)
```

## Reproducir

```bash
python3 update_data.py          # actualiza data/*.csv desde Yahoo
python3 test_engine.py          # regresion del engine
python3 test_vol_target_dm.py   # regresion de las factoriales
python3 mine_specs.py           # genera el espacio combinatorio (~189k specs)
python3 mine_run.py --workers 14    # corre long (~32 min en 16 cores)
python3 mine_run_short.py --workers 6  # corre short (~20 min)
python3 mine_filter.py          # filtro estadistico duro
python3 mine_validate.py        # walk-forward + costos de supervivientes
```

## Notas de seguridad

- Sin API keys ni credenciales en el repo. La única key embebida (`discover.py`) es la
  **pública** del cliente web de YouTube (está en su bundle JS, no da acceso a datos privados).
- Los archivos grandes de `cache/` (mine_results*, mine_specs*) están en `.gitignore`:
  son regenerables con los scripts acima.
- `vendor/x-tweet-fetcher/.git/` ignorado (historial de un repo de terceros).

## Licencia

Uso educativo/investigación. No es consejo financiero. Los backtests no garantizan resultados futuros.