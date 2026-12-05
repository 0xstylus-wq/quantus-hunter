#!/usr/bin/env python3
"""Catálogo de estrategias famosas extraídas de fuentes serias (papers, foros cuant,
webs de estrategias cuantificadas). Cada entrada es un spec ejecutable en engine.py.

Estas reglas son las más citadas/recomendadas en la web; se backtesteán todas contra
buy & hold con split IS/OOS. Las variantes sin SL declarado se barren con sweep_missing_sl.
"""

CATALOG = {
    # --- medias móviles ---
    "sma200_pullback_3down": dict(  # regla del Minero Sudaka / Scherman (referencia)
        universe=["SPY", "QQQ", "DIA", "IWM"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "sma50_pullback_3down": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 50},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "golden_cross_200x50_in": dict(  # cruce real SMA50 sobre SMA200, salida por cruce inverso (regla fiel del post 1eqnbrw)
        universe=["SPY", "QQQ", "DIA", "IWM"], filter=None,
        setup={"kind": "golden_cross", "n": 50, "slow": 200},
        entry="next_open", exit={"kind": "death_cross"}, sl=None, leverage=1),

    # --- RSI de reversión (Larry Connors y variantes populares) ---
    "rsi2_below_10": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 10}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "rsi2_below_5": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 5}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "rsi14_below_30": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 14, "level": 30}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- comprar el dip: N cierres caídos (regla clásica de blogs/quantifiedstrategies) ---
    "dip_2down_above200": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 2}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "dip_4down_above200": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 4}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- gaps: comprar gap-down con filtro alcista (estrategia de intradía popular) ---
    "gapdown_1pct_above200_tp_sl": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "gap_down", "pct": 1.0}, entry="next_open",
        exit={"kind": "tp_sl", "tp_pct": 1.5, "max_hold_days": 3}, sl=None, leverage=1),

    # --- time-based: mantener N días tras dip (regla 'hold 5 days' de foros) ---
    "dip_3down_hold5": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "max_hold", "days": 5}, sl=None, leverage=1),

    # --- stop fijo (lo que muchos gurús de redes venden: SL 2% / TP 4%) ---
    "dip_3down_tp4_sl2": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "tp_sl", "tp_pct": 4.0, "max_hold_days": 60}, sl={'mode': 'pct', 'v': 2.0}, leverage=1),

    # --- mismo setup en los otros ETFs del universo (robustez entre instrumentos) ---
    "scherman_qqq_only": dict(
        universe=["QQQ"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),
    "scherman_iwm_only": dict(
        universe=["IWM"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- contra-tendencia sin filtro (para medir cuánto aporta el filtro SMA200) ---
    "dip_3down_nofilter": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- comprar cuando el precio cierra MUY por debajo de SMA200 (comprar miedo) ---
    "deep_dip_below200": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "close_below_sma", "pct": 5}, entry="next_open",
        exit={"kind": "above_sma", "n": 200}, sl=None, leverage=1),

    # --- rsi extremo sin filtro de tendencia (regla vendida en redes) ---
    "rsi14_below_25_nofilter": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "rsi_dip", "n": 14, "level": 25}, entry="next_open",
        exit={"kind": "above_sma", "n": 50}, sl={'mode': 'pct', 'v': 7.0}, leverage=1),

    # --- momentum positivo: comprar racha de subas (trend following simple) ---
    "momentum_3up_above200": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "higher_closes", "k": 3}, entry="next_open",
        exit={"kind": "below_sma", "n": 20}, sl=None, leverage=1),

    # --- apalancamiento x2 de la mejor reversión (lo que pregonan los canales) ---
    "rsi2_below_10_x2": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 10}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=2),

    # --- variantes multi-ETF: la misma regla en los 4 a la vez (portfolio-level) ---
    "rsi2_below_10_all4": dict(
        universe=["SPY", "QQQ", "DIA", "IWM"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 10}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- stop de volatilidad (ATR) como los libros recomiendan ---
    "dip_3down_atr2sl": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl={'mode': 'atr14', 'mult': 2.0}, leverage=1),

    # --- stop de volatilidad porcentual (vol 14d) ---
    "rsi2_below_10_volsl3x": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 10}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl={'mode': 'vol14', 'mult': 3.0}, leverage=1),

    # --- gap-down sin filtro (la versión que publican los canales de day trading) ---
    "gapdown_2pct_nofilter_tp_sl": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "gap_down", "pct": 2.0}, entry="next_open",
        exit={"kind": "tp_sl", "tp_pct": 1.0, "max_hold_days": 1}, sl={'mode': 'pct', 'v': 1.0}, leverage=1),

    # --- comprar fin de mes / mantener semana (proxy: hold fijo tras dip corto) ---
    "dip_2down_hold3": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 2}, entry="next_open",
        exit={"kind": "max_hold", "days": 3}, sl=None, leverage=1),

    # --- SMA50 como filtro de salida (regla 'sell below sma50' de canales hispanos) ---
    "dip_3down_exit_sma50": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "below_sma", "n": 50}, sl=None, leverage=1),

    # --- deep dip con salida lenta (comprar pánico y esperar la recuperación) ---
    "deep_dip_below200_exit50": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "close_below_sma", "pct": 8}, entry="next_open",
        exit={"kind": "above_sma", "n": 50}, sl=None, leverage=1),

    # --- RSI2 en todos los ETFs con stop fijo (paquete 'completo' de redes) ---
    "rsi2_all4_sl3_tp6": dict(
        universe=["SPY", "QQQ", "DIA", "IWM"], filter={"kind": "sma", "n": 200},
        setup={"kind": "rsi_dip", "n": 2, "level": 15}, entry="next_open",
        exit={"kind": "tp_sl", "tp_pct": 6.0, "max_hold_days": 30}, sl={'mode': 'pct', "v": 3.0}, leverage=1),

    # --- momentum en QQQ (los canales de crecimiento usan QQQ) ---
    "momentum_4up_qqq_exit20": dict(
        universe=["QQQ"], filter={"kind": "sma", "n": 200},
        setup={"kind": "higher_closes", "k": 4}, entry="next_open",
        exit={"kind": "below_sma", "n": 20}, sl=None, leverage=1),

    # --- comprar en pánico extremo: RSI14 < 20 (sin filtro) con salida rápida ---
    "rsi14_below_20_exit5": dict(
        universe=["SPY"], filter=None,
        setup={"kind": "rsi_dip", "n": 14, "level": 20}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl={'mode': 'pct', "v": 10.0}, leverage=1),

    # --- SMA100 pullback (variante intermedia muy promocionada) ---
    "sma100_pullback_3down": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 100},
        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
        exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1),

    # --- SMA20 con filtro (scalping de reversión que venden en TikTok) ---
    "rsi2_below_20_fastexit": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 20},
        setup={"kind": "rsi_dip", "n": 2, "level": 20}, entry="next_open",
        exit={"kind": "above_sma", "n": 3}, sl={'mode': 'pct', "v": 1.5}, leverage=1),

    # --- Bollinger mean-reversion (regla viral reddit 2026: banda inferior -> media central) ---
    "bb20_k2_trend": dict(kind_bb=dict(n=20, k=2.0, trend=True)),
    "bb20_k15_trend": dict(kind_bb=dict(n=20, k=1.5, trend=True)),

    # --- IBS / Williams %R / CMO (QuantifiedStrategies substack oct-2026 '20 rule-based') ---
    "ibs_buy02_exit08_notrend": dict(kind_bb2=dict(bb_kind='ibs', buy_below=0.2, exit_above=0.8, trend=False)),
    "willr90_exit_sma10": dict(kind_bb2=dict(bb_kind='willr', buy_above=90, exit_sma=10, trend=True)),

    # Williams %R(5) real (fix audit fidelidad 2026-12-04): la fila 'WilliamsR5 QQQ' del
    # leaderboard era un proxy lowest_close n=5 sobre cierres. Esta es la formula autentica
    # de QS: (HH−C)/(HH−LL) con high/low reales, periodo 5, sin filtro trend.
    "willr5_90_exit_sma5": dict(kind_bb2=dict(bb_kind='willr', buy_above=90, exit_sma=5, trend=False, willr_n=5)),
    "cmo_neg40_exit_pos_trend": dict(kind_bb2=dict(bb_kind='cmo', buy_below=-40, exit_sign=1, trend=True)),

    # --- Bollinger del post viral (r/algotrading 1qdqnyl): las 3 variantes del autor.
    #     Integradas al leaderboard por auditoria multiagente (antes corrian fuera de results.json). ---
    "bb20_2_exit_mid": dict(kind_bb2=dict(bb_kind='bollinger', k_buy=2.0, k_exit=0.0)),
    "bb20_2_trend_exit_mid": dict(kind_bb2=dict(bb_kind='bollinger', k_buy=2.0, k_exit=0.0, trend=True)),
    "bb20_2_trend_exit_upper": dict(kind_bb2=dict(bb_kind='bollinger', k_buy=2.0, k_exit=2.0, trend=True)),

    # --- buy & hold implícito: setup siempre falso no aplica; se compara aparte ---
}
