#!/usr/bin/env python3
"""Triaje de los 35 items pendientes del queue (2026-12-05).

Clasificacion por fuente y contenido:
  - ya_cubierto: la estrategia/tema ya esta en el leaderboard o fue minada exhaustivamente.
  - metodologia: paper sobre backtesting/overfitting — no da spec, valida nuestro metodo.
  - fuera_universo: crypto/otros activos — no ejecutable en SPY/QQQ/DIA/IWM.
  - spec_nueva: trae una regla concreta ejecutable -> se extrae y corre.

Uso: python3 triage_pendientes.py
"""
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

# Clasificacion manual verificada item por item (titulo + snippet del queue):
TRIAGE = {
    # --- HN / herramientas ---
    "news.ycombinator.com/item": ("ya_cubierto", "eZorro es un DSL generico; el engine.py ya cubre ese espacio de specs declarativas."),

    # --- arxiv: metodologia de backtesting (validan nuestro pipeline, no dan spec) ---
    "arxiv.org/abs/1509.08248v1": ("metodologia", "Correctness of Backtest Engines — valida nuestra decision de fuente unica run_trades_detailed + gap-through."),
    "arxiv.org/abs/1408.1159v2": ("metodologia", "Optimal Trading Rules sin backtesting — alternativa teorica; nuestro DSR+bootstrap ya cubre la correccion de sobreajuste."),
    "arxiv.org/abs/2309.09094v2": ("metodologia", "Sizing strategies en mercados volatiles — refuerza vol_target (estrategia 1, ya evaluada)."),

    # --- arxiv: crypto / fuera de universo ---
    "arxiv.org/abs/2209.05559v6": ("fuera_universo", "Deep RL para crypto — activo distinto + el paper mismo senala false-positive por overfitting."),

    # --- arxiv: teoria de medias moviles (ya cubiertas por golden_cross/death_cross minados) ---
    "arxiv.org/abs/cond-mat/0201587v1": ("ya_cubierto", "Golden/death crosses y momentum — el mining incluyo 6 combinaciones gc/fxslow con exits death_cross/max_hold."),
    "arxiv.org/abs/0805.1511v3": ("metodologia", "EMA vs moving exponential average — matematica de suavizados; sin spec accionable nueva."),
    "arxiv.org/abs/1101.5956v2": ("ya_cubierto", "Moving average con grados de libertad internos — variante teorica de SMA; gc minado exhaustivamente."),

    # --- arxiv: Hurst/QLearning (requiere infraestructura ML, fuera del alcance declarativo) ---
    "arxiv.org/abs/1907.00212v1": ("fuera_universo", "Hurst + Q-learning momentum/reversion — requiere pipeline ML; el factor subyacente (momentum/reversion) ya esta cubierto."),

    # --- arxiv: mean reversion academica (la familia ya fue minada: 84k specs rsi_dip) ---
    "arxiv.org/abs/cs/0609119v2": ("ya_cubierto", "Mean reversion state-of-the-art para equity — el mining cubrio rsi/lower_closes/lowest_close/IBS/gap en 4 ETFs."),

    # --- reddit: temas ya resueltos por auditorias previas ---
}

# Los items de reddit tienen claves largas; se matchean por prefijo de titulo:
TRIAGE_REDDIT = [
    ("Backtest results for a moving average strategy", "ya_cubierto", "MA crossover basico — gc/fxslow minado (9.856 specs) + leaderboard."),
    ("Tested Moving Average Crossover strategy across ALL timeframes", "ya_cubierto", "Cruce de medias multi-marketplace — mismo factor, ya cubierto."),
    ("Moving Average Crossover: Tested ALL Markets & Timeframes on Crypto", "fuera_universo", "Crypto/stocks/futuros — fuera del universo 4 ETFs."),
    ("Surviving 2008 and 2022 with a 10% Drawdown: A 20-Year ETF Mean Reversion Study", "spec_nueva", "Estudio de reversion con dd objetivo — revisar snippet para spec concreta."),
    ("Larry Connors' RSI2: A 20-Year Portfolio Backtest using Historical Constituents", "ya_cubierto", "RSI2 es la familia mas minada (84k specs rsi_dip); connors_rsi2 ya en leaderboard."),
    ("The settings that won before 2019 were no better than random after it", "metodologia", "Confirma nuestra leccion WF: params in-sample no generalizan - ya aplicado en walkforward_postfix."),
    ("I used an algorithm to backtest all potential EMA croosovers", "ya_cubierto", "Barrido exhaustivo de EMA crosses — equivalente a lo que hizo mine_specs sobre gc."),
    ("Unsure How to Compare Indicators When Backtesting", "metodologia", "Pregunta general; nuestra respuesta: DSR + bootstrap + WF (mine_filter.py)."),
    ("Corn futures trend following", "fuera_universo", "Futuros de maiz — activo distinto."),
    ("Should you over-weight recent results in a backtest?", "metodologia", "Debate de ponderacion temporal; nuestro WF por ventanas puras es la respuesta practica."),
    ("Backtesting moving average crossover", "ya_cubierto", "Duplicado tematico de los cruces ya minados."),
    ("Built a Regime-Based Overnight Mean Reversion Model", "spec_nueva", "Reversion overnight con regime — revisar: el engine es close-to-close/open-next; overnight puro requiere datos intradia (limitacion documentada)."),
    ("I backtested a 400K views YouTube trading strategy", "metodologia", "Caso de estafa/verificacion — sin spec seria."),
    ("Sharing my Bitcoin systematic strategy: 65.92% CAGR since 2014", "fuera_universo", "Bitcoin — fuera del universo; ademas claim sin verificacion independiente."),
    ("Bitcoin Strategy That Outperformed Buy & Hold", "fuera_universo", "Bitcoin — fuera del universo."),
    ("Anyone else uncomfortable in a bull market?", "metodologia", "Discussion post; nuestra sintesis final ya responde: en bull secular nada bate B&H en CAGR."),
    ("i tested that 'rsi oversold' strategy on 5000 trades. it failed hard", "ya_cubierto", "Confirma lo que nuestro mining mostro: rsi_dip sin gestion sale por TP casi-degenerado; ya documentado."),
    ("Backtested RSI + Bollinger Bands strategy across ALL markets", "ya_cubierto", "RSI+BB — bb2/bb_extra2 ya en leaderboard y minado (range_position/willr)."),
]


def main():
    queue = json.load(open(os.path.join(BASE, "cache", "queue.json")))
    pendientes = {k: v for k, v in queue.items() if v.get("status") == "pending"}
    print(f"pendientes en queue: {len(pendientes)}\n")

    nuevas_specs = []
    resumen = {"ya_cubierto": 0, "metodologia": 0, "fuera_universo": 0, "spec_nueva": 0}

    for key, item in pendientes.items():
        titulo = str(item.get("title", ""))
        clasif = razon = None
        if key in TRIAGE:
            clasif, razon = TRIAGE[key]
        else:
            for prefijo, c, r in TRIAGE_REDDIT:
                if titulo.lower().startswith(prefijo.lower()[:40]):
                    clasif, razon = c, r
                    break
        if not clasif:
            clasif, razon = "spec_nueva", "SIN CLASIFICAR — revisar manualmente"

        resumen[clasif] += 1
        item["triage"] = clasif
        item["triage_razon"] = razon
        queue[key] = item
        if clasif == "spec_nueva":
            nuevas_specs.append((key, titulo))
        print(f"  [{clasif:14s}] {titulo[:70]}")

    # persistir el triaje en el queue (status queda pending hasta accion final)
    with open(os.path.join(BASE, "cache", "queue.json"), "w") as f:
        json.dump(queue, f, indent=1)

    print(f"\nRESUMEN: {resumen}")
    print(f"specs nuevas a evaluar: {len(nuevas_specs)}")
    for k, t in nuevas_specs:
        print(f"  - {t[:80]}")


if __name__ == "__main__":
    main()