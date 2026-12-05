#!/usr/bin/env python3
"""Genera cache/guia.html: guia visual interactiva de TODAS las estrategias del leaderboard.

Usa Chart.js (CDN) para los graficos. Cada estrategia tiene:
  - explicacion larga en castellano: que regla usa, como leerla, porque funciona o falla,
    fortalezas/debilidades y estado de la auditoria
  - chart maestro interactivo (compartido por familia): precio + indicadores + señales de
    compra/venta reales del backtest; se puede cambiar estrategia/familia/simbolo/zoom
  - equity compuesto vs buy&hold

Agrupadas en FAMILIAS conceptuales: medias moviles, RSI reversión, comprar el dip, gaps,
mantención fija, stops, momentum, apalancamiento, indicadores extras (BB/IBS/Williams/CMO).

Uso: python3 guide.py   -> escribe cache/guia.html"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, sma, rsi  # noqa: E402
from catalog import CATALOG  # noqa: E402
from simulator import run_trades, chart_series  # loop fiel con fechas + series decimadas  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'cache', 'guia.html')


# ---------- textos explicativos por estrategia (autor: este script, basados en spec+results) ----------
def explain_long(name, spec):
    """Genera la explicacion conceptual; el parrafo de 'que dice el backtest' usa los numeros reales."""
    return None  # se resuelve desde GUIDE_TEXT para las curadas y explain() fallback para el resto


GUIDE_TEXT = {
 "sma200_pullback_3down": ("La regla del Minero (Scherman/Sudaka). El arquetipo de todo nuestro catálogo.",
   "Busca mercados alcistas sanos: mientras SPY/QQQ/DIA/IWM coten por encima de su media de 200 días, el mercado está en régimen comprador. Dentro de ese régimen espera una mini-racha de 3 cierres consecutivos en baja — un respiro del mercado, no un derrumbe — y compra a la apertura siguiente. Sale cuando el precio vuelve a cerrar sobre su media de 5 días: cobra el rebote corto y se va, sin intentar adivinar topes. No usa stop loss a propósito: como el filtro SMA200 ya filtra los mercados en crisis, las posiciones abiertas durante caídas cortas suelen recuperarse."),
 "sma50_pullback_3down": ("Igual que la regla del Minero pero con régimen de 50 días.",
   "El filtro SMA50 es más rápido: entra antes en régimen alcista pero también se deja engañar por rebotes trampa en mercados bajistas. Compara mentalmente sus números contra sma200_pullback_3down: la diferencia entre ambas ES el valor del filtro de tendencia largo."),
 "golden_cross_200x50_in": ("Cruce dorado SMA50/SMA200 (trigger real desde fix 2026-12-04).",
   "El clásico 'cruce dorado': comprar cuando la media corta (50) cruza ARRIBA de la larga (200), salir en el death cross espejo. Antes esta spec estaba MUERTA (filtro y setup sobre la misma SMA = intersección vacía); el fix la convirtió en el cruce real del post original. OJO auditor B: sigue siendo frágil — n=9/ventana en walk-forward y W2 solo-realizado negativo; es una regla de ~2 trades/año, no un edge robusto. Útil como referencia cultural: es la regla más vendida de internet y suele llegar tarde a las fiestas."),
 "rsi2_below_10": ("RSI(2) < 10 de Larry Connors — la reversión corta más documentada.",
   "El RSI clásico mide sobreventa con 14 días; Connors lo llevó a solo 2 días para detectar pánico instantáneo. Con período 2, un valor bajo 10 significa que prácticamente los últimos dos cierres fueron caídas fuertes. Compra esa capitulación mínima en mercado alcista (filtro SMA200) y sale al cerrar sobre la media de 5 días. Funciona porque el SPY tiene micro-reversiones estadísticas: después de 2-3 rojos seguidos, lo más probable es un rebote de pocos días."),
 "rsi2_below_5": ("RSI(2) < 5: la misma regla pero exigiendo pánico más extremo.",
   "Dispara menos veces (menos operaciones = menos rentabilidad acumulada) pero con mejor promedio por trade. Es el experimento limpio de calidad vs cantidad dentro de la misma familia."),
 "rsi14_below_30": ("El RSI(14) < 30 de los libros de análisis técnico clásico.",
   "La sobreventa 'de manual' (Wilder, años 70). En índices modernos casi nunca llega a 30 sin haber mercado en crisis — por eso dispara poquísimo. Su presencia en el catálogo es para mostrar que la sabiduría popular está descalibrada: los mismos traders que usan RSI(14) lo miran sobre 40-50, no 30."),
 "rsi14_below_20_exit5": ("RSI(14) con umbral más agresivo (20).",
   "Bajar el umbral a 20 tampoco salva al indicador lento: sigue siendo un evento raro en índices alcistas. Muestra que el problema no es el umbral sino la ventana de 14 días, demasiado lenta para capturar pánico corto."),
 "rsi14_below_25_nofilter": ("RSI(14) < 25 sin filtro de tendencia y con stop del 7%.",
   "La versión 'vendidas en redes': sobreventa clásica + stop fijo, sin preguntar si el mercado está alcista. Sin régimen arriba, compra cuchillos caídos en 2008/2020 y el stop del 7% los corta en el peor punto posible."),
 "dip_2down_above200": ("Comprar 2 cierres caídos dentro de mercado alcista.",
   "La versión suave de comprar-el-dip: solo dos rojos seguidos. Dispara mucho (más de 800 operaciones) con win rate alto pero promedio chico por trade."),
 "dip_3down_above200": ("El dip de 3 cierres caídos — punto medio clásico.",
   "Más exigente que 2 rojos: espera una mini-corrección real. Menos señales, mejor filtradas. Es la base de varias variantes del catálogo (stops, hold fijo, sin filtro)."),
 "dip_4down_above200": ("Dip de 4 cierres caídos.",
   "Ya es una corrección seria dentro del régimen alcista; rara pero valiosa: cada señal concentra más rebote. Menos operaciones, mayor promedio."),
 "dip_3down_nofilter": ("La misma regla de 3 rojos SIN filtro SMA200 — el experimento de control.",
   "Sin preguntar si el mercado está arriba de la media larga, compra caídas también dentro de bear markets (2008: cada 'rebote' era continuación de la caída). Compará su drawdown contra dip_3down con filtro: esa diferencia numérica ES cuánto vale el filtro de tendencia."),
 "dip_3down_hold5": ("Compra 3 rojos y mantiene 5 días, gane o pierda.",
   "Regla fija de foros ('hold 5 days'). Reemplaza la lectura del rebote (cruce de SMA5) por un reloj. Suele cortar ganadores temprano y mantener perdedores: el experimento muestra que medir el rebote con la media corta importa."),
 "dip_3down_tp4_sl2": ("La receta de gurú de Instagram: TP +4% / SL −2%.",
   "Take profit fijo 4%, stop loss fijo 2%. Matemática engañosa: con win rate ~41% y riesgo/recompensa 2:1 parece ganadora, pero los stops cortan exactamente las posiciones que necesitaban aguantar el dip para rebotar. El backtest real la deja muy por debajo de su versión sin stop."),
 "dip_3down_atr2sl": ("Stop adaptado a volatilidad: 2x ATR(14).",
   "Lo que los libros SÍ recomiendan en vez del % fijo: el stop se ensancha cuando el mercado está agitado y se achica cuando está tranquilo. Sobrevive mejor los derrumbes ordenados pero igual corta posiciones que sin stop habrían rebotado."),
 "gapdown_1pct_above200_tp_sl": ("Comprar gaps bajistas del 1% en mercado alcista.",
   "El pánico nocturno (noticias, futuros) abre el mercado un salto debajo del cierre anterior. Estadísticamente la mayoría de los gaps chicos revierte el mismo día o al otro. Compra la apertura del gap y cobra +1.5% o cierra a los 3 días."),
 "gapdown_2pct_nofilter_tp_sl": ("Gaps del 2% sin filtro — lo que venden los canales de day trading.",
   "Un gap del 2% no es pánico irracional: suele ser una noticia REAL (earnings, macro). Sin exigir régimen alcista y con TP/SL fijos, la regla pierde plata en promedio. Su puesto en el catálogo es como contra-ejemplo."),
 "momentum_3up_above200": ("Momentum: comprar 3 cierres subiendo dentro de mercado alcista.",
   "La filosofía opuesta a comprar-el-dip: si ya está subiendo con fuerza, seguile la corriente y sal cuando la media de 20 días se rompa. En índices funciona menos que en acciones individuales (el índice ya diversifica momentum). Win rate bajo (~41%) porque el corte por SMA20 llega tarde."),
 "momentum_4up_qqq_exit20": ("Momentum puro sobre QQQ con salida media 20.",
   "La misma idea aplicada al Nasdaq, que tiene tendencias más largas. Aun así sufre el problema estructural del momentum en índices: pocas señales limpias y salidas tardías."),
 "rsi2_below_10_x2": ("RSI(2)<10 apalancada x2 — la fantasía de los canales.",
   "Duplica cada retorno de trade. Duplica también el drawdown y las rachas malas: donde la original aguantaba −19%, esta ve −35%+. Muestra por qué el apalancamiento no 'mejora' una regla, solo escala su riesgo real."),
 "rsi2_below_10_all4": ("RSI(2)<10 corriendo en los 4 ETFs a la vez.",
   "La misma regla diversificada: más señales (SPY+QQQ+DIA+IWM), equity más suave. Compara con rsi2_below_10 (solo SPY): casi el doble de operaciones y perfil más parejo."),
 "rsi2_below_10_volsl3x": ("RSI(2)<10 con stop a 3x volatilidad realizada.",
   "Stop que se adapta al estrés del mercado. Aun así: cualquier stop en una estrategia de reversión corta tiende a materializar pérdidas que la regla sin stop habría recuperado."),
 "deep_dip_below200": ("Comprar cuando el precio cierra muy debajo de su media de 200 días.",
   "'Comprar miedo' en escala grande: exige que SPY esté bajo su propia media anual. Sin filtro alcista arriba, esta es la regla que compró 2008 todo el camino abajo — salida recién al volver a cruzar la SMA200, un año después."),
 "scherman_qqq_only": ("Regla del Minero solo en QQQ.",
   "Misma mecánica que sma200_pullback_3down pero aplicada al Nasdaq: más volatilidad, rebotes más violentos, mejores promedios por trade y también drawdowns mayores."),
 "scherman_iwm_only": ("Regla del Minero solo en IWM (small caps).",
   "El ETF de empresas chicas tiene la dinámica opuesta a SPY: reversiones menos confiables. Es el test de '¿la regla funciona en todos lados o solo donde se diseñó?'."),
 # cola web / hallazgos
 "QS RSI2-15 same-close hold1d": ("RSI(2)<15 con entrada al mismo cierre y salida al día siguiente (QuantifiedStrategies).",
   "Variante del Connors publicada por QS: en vez de esperar la apertura, entra al cierre mismo de la señal y sale apenas un día después. Captura solo el rebote nocturno+apertura; muchas operaciones, promedio mínimo."),
 "QS SPY 3-down-1-day-hold": ("3 rojos seguidos con hold de exactamente 1 día (QuantifiedStrategies).",
   "La versión ultra-corta de comprar-el-dip: entra y sale al día siguiente. El rebote existe pero es tan chico que la comisión se lo come casi todo."),
 "QS buy-weakness 5day-low hold1d": ("Comprar cierre en mínimo de 5 días, mantener 1 día.",
   "'Buy weakness': el cierre quedó en el piso semanal -> probable rebote inmediato. Mismo problema que la anterior: edge real pero microscópico contra la fricción."),
 "QS 5day-low SMA200 exit sma5": ("Mínimo de 5 días con régimen alcista y salida por SMA5.",
   "La versión 'completa' del buy-weakness: le agrega el filtro SMA200 y una salida que deja correr el rebote en vez de cobrar a las 24hs. Pasa de irrelevante a sólida."),
 "TurnaroundTue gap1 close-hold1d": ("Gap del 1% con entrada al cierre, hold 1 día.",
   "Variante de calendario (giro del martes) simplificada: compra el gap al cierre y reza un día. Sin filtro ni salida inteligente, pierde en promedio."),
 "IBS QQQ trend rp20 SMA200 hold3d": ("IBS: comprar si el cierre quedó pegado al mínimo del día.",
   "El Internal Bar Strength es la regla de reversión más barata que existe: si el día cerró en el 20% inferior de su propio rango, compra. Con régimen alcista y hasta 3 días de mantención captura los rebotes intradiarios estadísticos."),
 "ReproQuant RSI2-10 SMA200 hold3d": ("RSI(2)<10 con salida a los 3 días (reproducción de ReproQuant).",
   "Intento publicado de reproducir el Connors con reloj en vez de media. El resultado público y el nuestro coinciden: funciona hasta ~2015 y se degride después — marca OOS roto."),
 "Cutler RSI3-10 QQQ exit sma5": ("RSI(3) estilo Cutler < 10 sobre QQQ, salida SMA5.",
   "La variante de R. Donahue (Street Smarts): RSI de 3 días con promedios simples (sin suavizado Wilder), umbral 10, en el Nasdaq que es más nervioso que el SPY. Nuestra mejor reversión auditada: win rate altísimo (~78%) y drawdown mínimo (~12%)."),
 "cutler_all4_exitsma5": ("Cutler RSI(3) extendida a los 4 ETFs.",
   "La misma regla en todo el universo: más señales pero promedios diluidos (SPY/DIA/IWM no rebotan tan lindo como QQQ)."),
 "cutler_qqq_sl2_tp6": ("Cutler con TP +6% / SL −2%.",
   "Versión con red fija publicada en foros. El stop del 2% vuelve a hacer de las suyas: corta rebotes que iban a ganar."),
 "cutler_qqq_sl3_tp8": ("Cutler con TP +8% / SL −3%.",
   "Relación riesgo/recompensa más holgada; sobrevive mejor pero sigue pagando el peaje del stop en reversión."),
 "cutler_qqq_exitsma5_sl3": ("Cutler salida SMA5 + stop 3%.",
   "Híbrido: deja correr el rebote con la media PERO corta si cae 3%. El stop rara vez se activa (la regla ya sale por SMA5 rápido) — por eso conserva casi todo el edge original."),
 "WilliamsR5 QQQ low-close exit sma5": ("Williams %R / mínimo de 5 días sobre QQQ, salida SMA5.",
   "El hallazgo web con mejor performance bruta del pipeline: comprar cuando el cierre está en su mínimo de 5 días (proxy de Williams %R extremo) en QQQ y salir al cruzar la media de 5. Ojo auditado: sin techo de mantención degenera en casi-buy&hold; con hold20 forzado sigue siendo top pero deja de ser 'edge puro'."),
 "rsi2_tp6_sl3_lvl20": ("Barrido propio: RSI(2)<20 + TP6/SL3 en los 4 ETFs.",
   "Una de nuestras variantes generadas por grid search. Rentabilidad alta con win rate pobre (46%): gana poco y pierde mucho pero a veces muy fuerte. Perfil psicológicamente difícil de operar."),
 "rsi2_tp6_sl3_lvl15": ("Barrido: RSI(2)<15 + TP6/SL3.",
   "Umbral más exigente de la misma receta; menos señales, mismo patrón de win rate bajo."),
 "rsi2_lvl15_tp8_sl3_hold30": ("RSI(2)<15 con TP8/SL3 y techo de 30 días.",
   "La variante con mejor neto del barrido RSI multi-ETF. El techo de mantención evita posiciones zombis; el perfil sigue siendo de win rate bajo."),
 "rsi2_lvl15_tp6_sl3_nohold": ("Misma receta sin techo de mantención (inválida bajo reglas v2).",
   "Existe solo para mostrar qué pasa cuando una posición tp/sl queda abierta indefinidamente: números inflados por posiciones eternas. Marcada y corregida en la corrección v2 del leaderboard."),
 "dip_2down_nosl_all4": ("Barrido: 2 rojos sin stop en los 4 ETFs.",
   "La regla más simple posible sobre todo el universo. Volumen enorme de operaciones, perfil parejo a la baja."),
 # bb / indicadores extra (specs declarativas no engine-style)
 "bb20_k2_trend": ("Banda de Bollinger: comprar cierre bajo la banda inferior (20, 2σ), salir en la media.",
   "El clásico de reversión con bandas. Con filtro alcista funciona parejo; el problema es que la salida en la media corta los ganadores apenas empiezan."),
 "bb20_k15_trend": ("Bollinger más suave: banda a 1.5σ.",
   "Más señales, peor promedio: cada 'toque de banda' menos extremo tiene menos rebote detrás."),
 "ibs_buy02_exit08_notrend": ("IBS puro sin filtro: cierre pegado al mínimo del día -> comprar; cerca del máximo -> vender.",
   "La regla estadística más citada en papers simples (Neely et al.): los días que cierran abajo de su rango rebotan al siguiente con ventaja pequeña pero constante. Sin régimen arriba también, aunque peor."),
 "willr90_exit_sma10": ("Williams %R > 90 (sobreventa extrema), salida media 10.",
   "El abuelo del IBS: Roy Williams medía lo mismo en escala 0-100. Con filtro alcista y salida más lenta que la SMA5."),
 "cmo_neg40_exit_pos_trend": ("Chande Momentum Oscillator bajo −40, sale al volver a positivo.",
   "Momentum de corto plazo: cuando el balance caídas/subas se inclina fuertemente hacia las rojas, espera y compra hasta que vuelve el verde. Familiar de Connors."),
}

FAMILIAS = [
 ("Medias móviles / régimen", ["sma200_pullback_3down", "sma50_pullback_3down", "golden_cross_200x50_in"]),
 ("RSI reversión corta (Connors)", ["rsi2_below_10", "rsi2_below_5", "rsi2_tp6_sl3_lvl20", "rsi2_tp6_sl3_lvl15",
   "rsi2_lvl15_tp8_sl3_hold30", "rsi2_lvl15_tp6_sl3_nohold", "rsi2_below_10_all4", "rsi2_below_10_volsl3x",
   "QS RSI2-15 same-close hold1d", "ReproQuant RSI2-10 SMA200 hold3d"]),
 ("RSI clásico (libros)", ["rsi14_below_30", "rsi14_below_20_exit5", "rsi14_below_25_nofilter"]),
 ("Cutler / QQQ", ["Cutler RSI3-10 QQQ exit sma5", "cutler_all4_exitsma5", "cutler_qqq_sl2_tp6",
   "cutler_qqq_sl3_tp8", "cutler_qqq_exitsma5_sl3"]),
 ("Comprar el dip (N rojos)", ["dip_2down_above200", "scherman_iwm_only",
   "dip_4down_above200", "dip_3down_nofilter", "dip_3down_hold5",
   "dip_3down_tp4_sl2", "dip_3down_atr2sl", "scherman_qqq_only", "QS SPY 3-down-1-day-hold"]),
 ("Debilidad de rango (IBS/Williams/mínimos)", ["IBS QQQ trend rp20 SMA200 hold3d", "QS buy-weakness 5day-low hold1d",
   "QS 5day-low SMA200 exit sma5", "WilliamsR5 QQQ low-close exit sma5"]),
 ("Gaps", ["gapdown_1pct_above200_tp_sl", "gapdown_2pct_nofilter_tp_sl", "TurnaroundTue gap1 close-hold1d"]),
 ("Momentum (seguir la corriente)", ["momentum_3up_above200"]),
 ("Contra-ejemplos y extremos", ["deep_dip_below200", "rsi2_below_10_x2", "dip_2down_nosl_all4"]),
]


def main():
    data = load_universe()
    results = json.load(open(os.path.join(BASE, 'cache', 'results.json')))
    audit = {}
    if os.path.exists(os.path.join(BASE, 'cache', 'audit.json')):
        audit = json.load(open(os.path.join(BASE, 'cache', 'audit.json')))
    q = json.load(open(os.path.join(BASE, 'cache', 'queue.json')))

    specs = {name: spec for name, spec in CATALOG.items() if 'kind_bb' not in spec and 'kind_bb2' not in spec}
    # FIX mapeo 2026-12-04: las claves del queue pueden empezar con 'spec::' (specs manuales)
    # o ser URLs crudas (items descubiertos). run_all genera spec_key='web:'+key[:60] en ambos
    # casos, asi que guide debe mapear igual: probar la clave tal cual y la variante con 'spec::'.
    for k, v in q.items():
        if v.get('spec'):
            specs[k.replace('spec::', '')] = v['spec']

    out = {}
    seen_keys = set()
    for name, spec in specs.items():
        # mapeo a la fila de results: probar clave normal, luego 'web:spec::'+name, 
        # luego la clave cruda del queue (run_all usa 'web:'+key[:60] sin prefijo spec::)
        rkey = name if name in results else ('web:spec::' + name)
        if rkey not in results:
            for qk in q:
                if 'web:' + qk[:60] == rkey or qk.replace('spec::', '') == name:
                    rkey = 'web:' + qk[:60]; break
        disp = name
        if rkey not in results and disp not in results:
            continue
        if rkey in seen_keys:   # dedup: la misma fila no debe aparecer dos veces
            continue
        seen_keys.add(rkey)
        try:
            trades_all, tidx = run_trades(spec, data)
        except Exception as e:
            print("skip", name, str(e)[:60]); continue
        charts = {s: chart_series(data[s], spec, keep_extra=tidx.get(s)) for s in trades_all}
        txt = GUIDE_TEXT.get(name)
        agg = results[rkey].get('agg') or {}
        out[name] = dict(
            title=txt[0] if txt else name, concept=txt[1] if txt else "",
            explain_html="", key=rkey, agg=agg, audit=audit.get(rkey, {}),
            spec_summary=summarize_spec(spec),
            url=(next((v.get('url') for kk, v in q.items() if kk.replace('spec::', '') == name), None)),
            charts={s: {kk: (vv if kk == 'dates' else [None if v is None else round(v, 4) for v in vv])
                        for kk, vv in c.items()} for s, c in charts.items()},
            trades=trades_all)

    familias = []
    used = set()
    for fam, members in FAMILIAS:
        mm = [m for m in dict.fromkeys(members) if m in out and m not in used]
        used.update(mm)
        if mm:
            familias.append((fam, mm))
    leftovers = [n for n in sorted(out) if n not in used]
    if leftovers:
        familias.append(("Otros (cola web / variantes)", leftovers))

    html = TEMPLATE.replace('/*__DATA__*/', json.dumps(out)).replace(
        '/*__FAM__*/', json.dumps(familias)).replace('__N__', str(len(out)))
    with open(OUT + '.tmp', 'w') as f:
        f.write(html)
    os.replace(OUT + '.tmp', OUT)
    print(f"escrito {OUT}: {len(out)} estrategias en {len(familias)} familias")


def summarize_spec(spec):
    bits = []
    if spec.get('universe'): bits.append('/'.join(spec['universe']))
    f = spec.get('filter')
    if f and f['kind'] == 'sma': bits.append(f">SMA{f['n']}")
    s = spec['setup']; k = s['kind']
    if k == 'lower_closes': bits.append(f"{s['k']} cierres en baja")
    elif k == 'higher_closes': bits.append(f"{s['k']} cierres en alza")
    elif k == 'rsi_dip': bits.append(f"RSI({s.get('n',14)})<{s['level']}")
    elif k == 'lowest_close': bits.append(f"cierre=min {s.get('n',5)}d")
    elif k == 'range_position': bits.append(f"IBS<{s.get('buy_below')}")
    elif k == 'gap_down': bits.append(f"gap<-{s['pct']}%")
    elif k == 'close_below_sma': bits.append("bajo media larga")
    x = spec['exit']
    if x['kind'] == 'above_sma': bits.append(f"sale >SMA{x['n']}")
    elif x['kind'] == 'below_sma': bits.append(f"sale <SMA{x['n']}")
    elif x['kind'] == 'max_hold': bits.append(f"hold {x.get('days')}d")
    elif x['kind'] == 'tp_sl': bits.append(f"TP+{x.get('tp_pct')}/SL-{(spec.get('sl') or {}).get('v','?')}")
    if spec.get('sl'): bits.append(f"stop {spec['sl'].get('v', str(spec['sl']))}")
    if spec.get('leverage', 1) != 1: bits.append(f"x{spec['leverage']}")
    return " · ".join(bits)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Hunting — Guía visual de estrategias</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
 body{font-family:system-ui,sans-serif;background:#0f1115;color:#e6e9ef;margin:0;font-size:14px}
 header{padding:16px 22px;border-bottom:1px solid #232833;position:sticky;top:0;background:#0f1115;z-index:9}
 h1{font-size:18px;margin:0}.meta{color:#8b93a3;font-size:12.5px;margin-top:4px}
 #wrap{display:flex;height:calc(100vh - 66px)}
 #side{width:310px;overflow-y:auto;border-right:1px solid #232833;padding:10px 8px}
 .fam{color:#8b93a3;font-size:11.5px;text-transform:uppercase;letter-spacing:.6px;margin:14px 6px 4px}
 .item{padding:7px 10px;border-radius:8px;cursor:pointer;font-size:13px;line-height:1.35;border:1px solid transparent}
 .item:hover{background:#171b22}.item.sel{background:#1b2430;border-color:#2f6fb0}
 .stt{font-size:9.5px;font-weight:700;padding:1px 6px;border-radius:8px;margin-left:4px;vertical-align:middle}
 .ok{background:#143423;color:#5fd48f}.rev{background:#3d2f14;color:#e8b64c}
 #main{flex:1;overflow-y:auto;padding:20px 26px;max-width:1100px}
 h2{font-size:17px;margin:0 0 2px}.rule{color:#9ecbff;font-size:13px;margin-bottom:12px}
 .concept{background:#151a22;border-left:3px solid #2f6fb0;padding:12px 15px;line-height:1.7;max-width:840px;margin-bottom:14px}
 .verdict{margin:10px 0 16px;font-size:13.5px;color:#c9d1dc;max-width:840px}
 .cards{display:flex;gap:9px;flex-wrap:wrap;margin:12px 0}
 .card{background:#161a21;border:1px solid #232833;border-radius:9px;padding:7px 13px;min-width:84px}
 .card b{display:block;font-size:16px}.card span{font-size:10.5px;color:#8b93a3}
 .row{display:flex;gap:8px;align-items:center;margin:10px 0;flex-wrap:wrap}
 select,button{background:#1b212b;color:#e6e9ef;border:1px solid #303845;border-radius:7px;padding:6px 10px;font-size:13px}
 .chartbox{position:relative;height:430px;background:#12151b;border:1px solid #232833;border-radius:10px;padding:8px}
 .eqbox{position:relative;height:260px;margin-top:14px;background:#12151b;border:1px solid #232833;border-radius:10px;padding:8px}
 .legend{font-size:12px;color:#8b93a3;margin:7px 2px}
 table{border-collapse:collapse;font-size:12.5px;margin-top:12px;width:100%;max-width:940px}
 th,td{padding:5px 9px;border-bottom:1px solid #1f242e;text-align:right}th{color:#8b93a3;position:sticky;top:0;background:#0f1115}
 td.l{text-align:left}.pos{color:#4caf7d}.neg{color:#e05c5c}tr:hover td{background:#161b23}
 .src a{color:#7ab8ff;font-size:12.5px}
</style></head><body>
<header><h1>Hunting — Guía visual de las __N__ estrategias</h1>
<div class="meta">Agrupadas por concepto. El gráfico maestro muestra el precio con los indicadores que la estrategia realmente mira y cada compra (▲) / venta (▼) del backtest. Cambiá símbolo o zoom; hacé click en una fila de trades para centrar ahí.</div></header>
<div id="wrap"><div id="side"></div><div id="main">Elegí una estrategia…</div></div>
<script>
const D=/*__DATA__*/, FAM=/*__FAM__*/;
let sel=null, sym=null, zoom='full', chart=null, eqChart=null;

function fmt(v,s='',w=1){return v==null?'—':v.toLocaleString('es',{minimumFractionDigits:w,maximumFractionDigits:w})+s}
function findIdx(dates,d){let lo=0,hi=dates.length-1;while(lo<=hi){const m=(lo+hi)>>1;if(dates[m]===d)return m;if(dates[m]<d)lo=m+1;else hi=m-1}return -1;}

function buildDatasets(s,ch,trs,zoomMode){
  let i0=0,i1=ch.close.length-1;
  if(zoomMode!=='full'){const c=findIdx(ch.dates,zoomMode);if(c>=0){i0=Math.max(0,c-45);i1=Math.min(i1,c+45)}}
  const dates=ch.dates.slice(i0,i1+1);
  const ds=[{label:'cierre',data:ch.close.slice(i0,i1+1).map((v,k)=>({x:dates[k],y:v})),borderColor:'#dfe5ee',pointRadius:0,borderWidth:1.6,tension:0}];
  // con parsing:false Chart.js no tolera nulls sueltos en datasets de linea -> filtrar
  if(ch.sma_f)ds.push({label:'SMA régimen',data:ch.sma_f.slice(i0,i1+1).map((v,k)=>v==null?null:{x:dates[k],y:v}).filter(Boolean),borderColor:'#e8b64c',pointRadius:0,borderWidth:1.2,tension:0});
  if(ch.sma_x)ds.push({label:'SMA salida',data:ch.sma_x.slice(i0,i1+1).map((v,k)=>v==null?null:{x:dates[k],y:v}).filter(Boolean),borderColor:'#7ab8ff',borderDash:[5,4],pointRadius:0,borderWidth:1.2,tension:0});
  // señales como scatter
  const buys=[],sells=[];
  for(const t of trs){const ei=findIdx(ch.dates,t.entry),xi=findIdx(ch.dates,t.exit);
    if(ei<i0||ei>i1)continue;
    buys.push({x:dates[ei-i0],y:ch.close[ei]});
    if(xi<=i1)sells.push({x:dates[xi-i0],y:ch.close[xi],win:t.net>0});}
  ds.push({label:'compra',type:'scatter',showLine:false,data:buys,pointStyle:'triangle',pointRadius:5.5,backgroundColor:'#4caf7d'});
  ds.push({label:'venta ganadora',type:'scatter',showLine:false,data:sells.filter(p=>p.win),pointStyle:'triangle',rotation:180,pointRadius:5.5,backgroundColor:'#4caf7d'});
  ds.push({label:'venta perdedora',type:'scatter',showLine:false,data:sells.map(p=>({...p})).filter((_,k)=>!sells[k].win),pointStyle:'triangle',rotation:180,pointRadius:5.5,backgroundColor:'#e05c5c'});
  return {dates,ds};
}

function render(){
 const s=D[sel],m=document.getElementById('main');
 if(!sym||!(sym in s.charts))sym=Object.keys(s.charts)[0];
 const a=s.agg,au=s.audit||{};
 m.innerHTML=`<h2>${s.title}</h2>
  <div class="rule">${s.spec_summary}</div>
  ${s.url?`<div class="src"><a href="${s.url}" target="_blank">fuente original ↗</a></div>`:''}
  <div class="cards">
   <div class="card"><b>${fmt(a.n)}</b><span>operaciones</span></div>
   <div class="card"><b>${fmt(a.wr,'%')}</b><span>win rate</span></div>
   <div class="card"><b style="color:${a.ret_net>0?'#4caf7d':'#e05c5c'}">${fmt(a.ret_net,'%')}</b><span>neto compuesto*</span></div>
   <div class="card"><b>${fmt(a.dd,'%')}</b><span>máx drawdown</span></div>
   <div class="card"><b style="color:${au.status==='OK'?'#5fd48f':'#e8b64c'}">${au.status||'—'}</b><span>auditoría</span></div>
  </div>
  <div class="concept">${s.concept||'(variante generada por barrido de parámetros — ver la regla arriba y su familia en el menú)'}</div>
  ${au.flags&&au.flags.length?`<div class="verdict">⚠ Auditoría: ${au.flags.join(' · ')}</div>`:''}
  <div class="row"><label>símbolo</label><select id="sym">${Object.keys(s.charts).map(k=>`<option ${k===sym?'selected':''}>${k}</option>`).join('')}</select>
   <label>zoom</label><select id="zoom">
    <option value="full" ${zoom==='full'?'selected':''}>historia completa (~2005→hoy)</option>
    <option value="2019-01-01" ${zoom==='2019-01-01'?'selected':''}>últimos años</option>
    <option value="2008-01-01" ${zoom==='2008-01-01'?'selected':''}>crisis 2008</option>
    <option value="2020-02-01" ${zoom==='2020-02-01'?'selected':''}>covid 2020</option></select>
   <button id="reset">reiniciar zoom</button></div>
  <div class="chartbox"><canvas id="ch1"></canvas></div>
  ${s.charts[sym].rsi?`<div style="position:relative;height:150px;margin-top:12px;background:#12151b;border:1px solid #232833;border-radius:10px;padding:8px"><canvas id="ch2"></canvas></div>`:''}
  <h3 style="margin:16px 0 4px;font-size:14.5px">Equity compuesto de la estrategia vs buy&hold (${sym})</h3>
  <div class="eqbox"><canvas id="ch3"></canvas></div>
  <div class="legend">*cada trade aplica al 100% del capital y se compone; entre operaciones el capital queda en cash. Por eso no es comparable cara a cara con buy&hold: mirá la forma de la curva, no solo el número final.</div>
  <h3 style="margin:16px 0 2px;font-size:14.5px">Operaciones (${s.trades[sym].length})</h3>
  <table id="tr"><tr><th class="l">compra</th><th class="l">venta</th><th>P&L neto %</th><th class="l">motivo salida</th></tr>
   ${s.trades[sym].slice(0,400).map(t=>`<tr data-e="${t.entry}"><td class="l">${t.entry}</td><td class="l">${t.exit}</td><td class="${t.net>0?'pos':'neg'}">${fmt(t.net,'%',2)}</td><td class="l">${{SL:'stop loss',TP:'take profit',EXIT:'cruce de media',TIME:'plazo fijo',OPEN:'sigue abierta'}[t.reason]||t.reason}</td></tr>`).join('')}
  </table>`;
 const ch=s.charts[sym],trs=s.trades[sym];
 const {dates,ds}=buildDatasets(s,ch,trs,zoom);
 if(chart)chart.destroy();
 chart=new Chart(document.getElementById('ch1'),{type:'line',data:{labels:dates,datasets:ds},
  options:{animation:false,responsive:true,maintainAspectRatio:false,parsing:false,normalized:true,
   scales:{x:{ticks:{maxTicksLimit:9,color:'#8b93a3'},grid:{color:'#1f242e'}},y:{ticks:{color:'#8b93a3',callback:v=>'$'+v.toFixed(0)},grid:{color:'#1f242e'}}},
   plugins:{legend:{labels:{color:'#c9d1dc',boxWidth:14,filter:i=>!['venta ganadora'].includes(i.text)}}}}});
 if(ch.rsi){const cv=document.getElementById('ch2');if(window.rsiC)window.rsiC.destroy();
  window.rsiC=new Chart(cv,{type:'line',data:{labels:dates,datasets:[{label:`RSI(${s.spec_summary.match(/RSI\((\d+)/)?.[1]||''})`,data:(ch.rsi||[]).slice(0,dates.length).map((v,k)=>v==null?null:{x:dates[k],y:v}).filter(Boolean),borderColor:'#c58af9',pointRadius:0,borderWidth:1.2}]},
   options:{animation:false,responsive:true,maintainAspectRatio:false,parsing:false,normalized:true,scales:{x:{display:false},y:{min:0,max:100,ticks:{color:'#8b93a3'},grid:{color:'#1f242e'}}},plugins:{legend:{labels:{color:'#c9d1dc'}}}}});}
 // equity vs bh
 const eq=[{x:ch.dates[0],v:1}],bh=ch.close[0];
 for(const t of trs){const p=eq[eq.length-1];eq.push({x:t.entry,v:p.v},{x:t.exit,v:p.v*(1+t.net/100)});}
 if(eqChart)eqChart.destroy();
 eqChart=new Chart(document.getElementById('ch3'),{type:'line',data:{labels:ch.dates,datasets:[
   {label:'estrategia (neta)',data:eq.map(p=>({x:p.x,y:(p.v-1)*100})),borderColor:'#4caf7d',pointRadius:0,borderWidth:1.8},
   {label:'buy & hold',data:ch.close.map((c,i)=>({x:ch.dates[i],y:(c/bh-1)*100})),borderColor:'#e8b64c',pointRadius:0,borderWidth:1.2}]},
  options:{animation:false,responsive:true,maintainAspectRatio:false,parsing:false,normalized:true,
   scales:{x:{ticks:{maxTicksLimit:9,color:'#8b93a3'},grid:{color:'#1f242e'}},y:{ticks:{color:'#8b93a3',callback:v=>v+'%'},grid:{color:'#1f242e'}}},
   plugins:{legend:{labels:{color:'#c9d1dc'}}}}});
 document.querySelectorAll('#tr tr[data-e]').forEach(r=>r.onclick=()=>{zoom=r.dataset.e;render();document.querySelector('.chartbox').scrollIntoView({behavior:'smooth',block:'center'})});
 document.getElementById('sym').onchange=e=>{sym=e.target.value;render()};
 document.getElementById('zoom').onchange=e=>{zoom=e.target.value;render()};
 document.getElementById('reset').onclick=()=>{zoom='full';render()};
}

const side=document.getElementById('side');
for(const [fam,members] of FAM){
 const h=document.createElement('div');h.className='fam';h.textContent=fam;side.appendChild(h);
 for(const n of members){const d=D[n],st=(d.audit||{}).status||'—';
  const el=document.createElement('div');el.className='item';
  el.innerHTML=`${n}<span class="stt ${st==='OK'?'ok':st==='REVISAR'?'rev':''}">${st}</span><div style="font-size:10.5px;color:#8b93a3">${d.spec_summary.slice(0,64)}</div>`;
  el.onclick=()=>{document.querySelectorAll('.item').forEach(x=>x.classList.remove('sel'));el.classList.add('sel');sel=n;sym=null;zoom='full';render()};
  side.appendChild(el);}}
side.querySelector('.item').click();
</script></body></html>"""

if __name__ == '__main__':
    main()
