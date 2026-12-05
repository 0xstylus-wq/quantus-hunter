"""
Motor de backtest generico para estrategias de reversion/en-tendencia sobre ETFs US.

Cada estrategia es un dict con campos declarativos:
  name        : nombre
  universe    : lista de simbolos (SPY, QQQ, DIA, IWM)
  timeframe   : '1d' (unico soportado por ahora)
  filter      : None | {'kind':'sma','n':200}          -> close > SMA(n)
  setup       : {'kind':'lower_closes','k':3}          -> k cierres decrecientes
              | {'kind':'higher_closes','k':3}         -> k cierres crecientes (short no soportado: se marca N/A)
              | {'kind':'rsi_dip','n':14,'level':30}   -> RSI < level
              | {'kind':'lowest_close','n':5}          -> cierre <= min de últimos n cierres (buy-weakness)
              | {'kind':'range_position','n':1,'buy_below':0.2}  -> IBS: cierre pegado al mínimo del rango n-días
              | {'kind':'gap_down','pct':1.0}          -> apertura X% bajo cierre anterior
              | {'kind':'close_below_sma','n':20}      -> cierre debajo de SMA(n) (compra caida)
              | {'kind':'never'}                       -> sin setup propio: el filtro actua como régimen continuo
                (ej. filter={'kind':'sma_above_true'} con 'in regime' = comprar; solo para rotación/estacionalidad)
  entry       : 'next_open' (default) | 'same_close'
  exit        : {'kind':'above_sma','n':5,'at':'next_open'}   primer cierre > SMA(n), salir apertura siguiente
              | {'kind':'below_sma','n':10,...}
              | {'kind':'tp_sl','tp_pct':.. }                  take profit % (salida al toque intradia)
              | {'kind':'max_hold','days':N}                   cerrar a las N velas
  sl          : None | {'mode':'pct','v':0.4} | {'mode':'vol14','mult':2} | {'mode':'atr14','mult':2}
  leverage    : float (default 1) -> se reporta apalancado y no apalancado
  source      : url/credito

Modelo pesimista: si la vela toca SL y a la vez hay senal de salida, gana el SL.
Comision por lado configurable (default 5 bps). Precios ajustados (adjclose-scaling).
"""
import csv, os, math

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
COMMISSION = 0.0005

def load_csv(path):
    rows = []
    with open(path) as f:
        for line in f:
            p = line.strip().split(',')
            if len(p) != 6 or not p[0][:4].isdigit(): continue
            d, o, h, l, c, adjc = p
            fac = float(adjc) / float(c)
            rows.append(dict(date=d, o=float(o)*fac, h=float(h)*fac, l=float(l)*fac, c=float(adjc)))
    return rows

def sma(v, n):
    out = [None]*len(v); s = 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n: s -= v[i-n]
        if i >= n-1: out[i] = s/n
    return out

def rsi(closes, n=14, kind='wilder'):
    # kind='wilder': suavizado exponencial recursivo (Connors/DailyFX).
    # kind='cutler': media simple de ganancias/pierdidas (Cutler RSI) — mas estable, menos signals extremas.
    out = [None]*len(closes)
    if kind == 'cutler':
        for i in range(n, len(closes)):
            gains = sum(max(closes[j]-closes[j-1], 0) for j in range(i-n+1, i+1)) / n
            losses = sum(max(closes[j-1]-closes[j], 0) for j in range(i-n+1, i+1)) / n
            out[i] = 100 - 100/(1+gains/losses) if losses else 100.0
        return out
    g=l=0.0
    for i in range(1, len(closes)):
        d = closes[i]-closes[i-1]
        if i <= n:
            g += max(d,0); l += max(-d,0)
            if i == n:
                ag, al = g/n, l/n
                out[i] = 100 - 100/(1+ag/al) if al else 100.0
        else:
            ag = (ag*(n-1) + max(d,0))/n
            al = (al*(n-1) + max(-d,0))/n
            out[i] = 100 - 100/(1+ag/al) if al else 100.0
    return out

def vol14(closes, i):
    if i < 14: return None
    return sum(abs(closes[k]/closes[k-1]-1.0) for k in range(i-13, i+1))/14.0

def atr(rows, i, n=14):
    if i < n: return None
    s = 0.0
    for k in range(i-n+1, i+1):
        r = rows[k]; pc = rows[k-1]['c']
        s += max(r['h']-r['l'], abs(r['h']-pc), abs(r['l']-pc))
    return s/n

def setup_ok_at(rows, closes, ind, spec, i):
    k = spec['kind']
    if k == 'never':
        return False
    if k in ('lowest_close', 'highest_close'):
        # cierre en el mínimo (o máximo) de los últimos n cierres; soporta lookback_back para salidas
        nb = spec.get('n', 5)
        if i < nb - 1: return False
        window = closes[i-nb+1:i+1]
        return closes[i] <= min(window) if k == 'lowest_close' else closes[i] >= max(window)
    if k == 'range_position':
        # IBS-like: posición del cierre dentro del rango n-días < buy_below (o > si sell_above)
        nb = spec.get('n', 1)
        if i < nb - 1: return False
        hh = max(r['h'] for r in rows[i-nb+1:i+1])
        ll = min(r['l'] for r in rows[i-nb+1:i+1])
        if hh == ll: return False
        rp = (closes[i] - ll) / (hh - ll)
        if 'buy_below' in spec: return rp < spec['buy_below']
        return rp > spec.get('sell_above', 0.85)
    if k == 'rsi_dip':
        r = ind['rsi'][i]
        return r is not None and r < spec['level']
    if k == 'lower_closes':
        # FIX audit multiagente 2026-12-03: la version anterior tenia un fallback `or _lc(...)`
        # (precedencia and/or) que aceptaba cualquier racha con >=1 rojo dentro de la ventana,
        # inflando las senales x2.3 en SPY. Definicion estricta: k cierres consecutivos decrecientes.
        m = spec['k']
        if i < m: return False
        return all(closes[i-j] < closes[i-j-1] for j in range(m))
    if k == 'higher_closes':
        m = spec['k']
        return all(closes[i-j] > closes[i-j-1] for j in range(m)) and i >= m and closes[i-m] < closes[i-m+1]
    if k == 'gap_down':
        return (rows[i]['o']/closes[i-1]-1)*100 <= -spec['pct']
    if k == 'close_below_sma':
        s = ind['sma_f'][i]
        return s is not None and closes[i] < s
    if k == 'golden_cross':
        # SMA rapida (n) cruza hacia arriba a la lenta (slow): regimen alcista recien iniciado.
        # FIX audit fidelidad 2026-12: la spec anterior usaba close_below_sma sobre la misma
        # sma del filtro -> interseccion vacia (0 setups). Ahora es el cruce real del post.
        s, l = ind['sma_fast'][i], ind['sma_slow'][i]
        sp, lp = ind['sma_fast'][i-1], ind['sma_slow'][i-1]
        if None in (s, l, sp, lp): return False
        return s > l and sp <= lp
    raise ValueError(f"setup kind {k}")

def _lc(closes, i, m):
    """m cierres estrictamente decrecientes (c[i]<c[i-1]<...<c[i-m+1])"""
    return all(closes[i-j] < closes[i-j-1] for j in range(1, m))

def run_trades_detailed(strat, data, commission=COMMISSION):
    """FUENTE UNICA DE VERDAD del loop de ejecucion. Devuelve por simbolo la lista de trades
    con fechas, indices de vela (entrada/salida), precio y motivo — para que simulator/guide/
    costs consuman ESTO en vez de reimplementar el loop (fix arquitectonico 2026-12-04:
    antes cada artefacto tenia su copia y los fixes del motor se propagaban a mano).

    Cada trade: dict(entry_date, exit_date, entry_i, exit_i, reason, gross, net, px_in, px_out)
    Tambien devuelve 'marked_idx' por simbolo (velas con marcas para charts)."""
    per = {}
    marked = {}
    for sym in strat.get('universe', []):
        if sym not in data: continue
        rows = data[sym]
        closes = [r['c'] for r in rows]
        n = len(rows)
        f = strat.get('filter')
        ind = {}
        ind['sma_f'] = sma(closes, f['n']) if f and f['kind']=='sma' else [None]*n
        need_rsi = strat['setup']['kind'] == 'rsi_dip'
        ind['rsi'] = rsi(closes, strat['setup'].get('n',14), strat['setup'].get('rsi_kind','wilder')) if need_rsi else [None]*n
        if strat['setup']['kind'] == 'golden_cross':
            ind['sma_fast'] = sma(closes, strat['setup'].get('n', 50))
            ind['sma_slow'] = sma(closes, strat['setup'].get('slow', 200))
        ex = strat['exit']
        exit_sma_n = None
        if ex['kind'] in ('above_sma','below_sma'): exit_sma_n = ex['n']
        ind['sma_x'] = sma(closes, exit_sma_n) if exit_sma_n else [None]*n

        setups = set()
        for i in range(30, n):
            if f and f['kind']=='sma' and (ind['sma_f'][i] is None or closes[i] <= ind['sma_f'][i]): continue
            if setup_ok_at(rows, closes, ind, strat['setup'], i):
                setups.add(i)

        trades = []
        idxs_seen = set()
        i = 0
        while i < n-1:
            if i in setups:
                s = i
                e = i if strat.get('entry') == 'same_close' else i+1
                if e >= n: break
                px_in = closes[s] if strat.get('entry')=='same_close' else rows[e]['o']
                slv = strat.get('sl')
                if slv is None: sl = -1.0
                elif slv['mode']=='pct':  sl = px_in*(1-slv['v']/100.0)
                elif slv['mode']=='vol14':
                    v = vol14(closes, s)
                    if v is None: i+=1; continue
                    sl = px_in*(1-slv['mult']*v)
                elif slv['mode']=='atr14':
                    a = atr(rows, s)
                    if a is None: i+=1; continue
                    sl = px_in*(1-slv['mult']*a/px_in)
                else: raise ValueError(slv['mode'])
                tp = ex.get('tp_pct')
                exit_px, exit_i, reason = None, None, None
                j = e
                while j < n:
                    r = rows[j]
                    if sl > 0 and r['l'] <= sl:
                        # GAP-THROUGH FIX (audit ejecucion 2026-12): si el open ya salta el stop,
                        # se ejecuta en el open (peor que el stop), no en el stop exacto.
                        exit_px = r['o'] if r['o'] < sl else sl
                        exit_i, reason = j, 'SL'; break
                    if tp and r['h'] >= px_in*(1+tp/100.0):
                        exit_px, exit_i, reason = px_in*(1+tp/100.0), j, 'TP'; break
                    if ex['kind']=='above_sma' and j>e and ind['sma_x'][j-1] is not None and closes[j-1] > ind['sma_x'][j-1]:
                        exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                    if ex['kind']=='below_sma' and j>e and ind['sma_x'][j-1] is not None and closes[j-1] < ind['sma_x'][j-1]:
                        exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                    if ex['kind']=='death_cross' and j>e and None not in (ind.get('sma_fast',[None]*n)[j-1], ind.get('sma_slow',[None]*n)[j-1], ind.get('sma_fast',[None]*n)[j-2], ind.get('sma_slow',[None]*n)[j-2]):
                        # FIX lookahead 2026-12-05 (auditoria P0-5): el cruce se detecta con los
                        # cierres de j-1 y j-2 (datos disponibles ANTES del open de j) y se ejecuta
                        # al open de j. Antes se usaba sma[j] (cierre de la vela de ejecución), lo
                        # que era imposible en vivo: +135pp ficticios en golden_cross 20x100 SPY.
                        # Mismo patron que above_sma/below_sma (lineas superiores), que ya era correcto.
                        if ind['sma_fast'][j-1] <= ind['sma_slow'][j-1] and ind['sma_fast'][j-2] > ind['sma_slow'][j-2]:
                            exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                    if ex['kind']=='max_hold' and j >= e + ex.get('days', 999):
                        exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                    if ex['kind']=='tp_sl' and ex.get('max_hold_days') and j >= e + ex['max_hold_days']:
                        exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                    j += 1
                if exit_px is None:
                    exit_px, exit_i, reason = rows[n-1]['c'], n-1, 'OPEN'
                gross = (exit_px/px_in - 1.0)*100
                net = ((exit_px*(1-commission))/(px_in/(1-commission)) - 1.0)*100
                lev = strat.get('leverage', 1)
                trades.append(dict(entry=rows[e]['date'], exit=rows[exit_i]['date'], reason=reason,
                                   entry_i=e, exit_i=exit_i, px_in=px_in, px_out=exit_px,
                                   gross=gross*lev if lev!=1 else gross, net=net*lev if lev!=1 else net))
                idxs_seen.update(range(e, min(exit_i + 2, n)))   # velas de las marcas (para charts)
                i = exit_i + 1 if reason != 'OPEN' else n
            else:
                i += 1
        per[sym] = trades
        marked[sym] = sorted(idxs_seen)
    return per, marked


def _mtm_drawdown(rows, trades):
    """Drawdown max sobre la curva de equity MARK-TO-MARKET diaria (FIX auditoria P0-1 2026-12-05).

    Antes el dd se medía solo en las fronteras de trade (eq *= retorno al cerrar), lo que ocultaba
    por completo las caídas intra-trade: una posición que baja -60% y luego recupera a +8% mostraba
    dd~0.3%. Eso hacía que las 126 supervivientes del mining reportaran Calmar 93-527 (imposibles).

    Reconstrucción: los trades del engine son secuenciales y no solapan (i avanza a exit_i+1 tras
    cada salida), así que para cada día se puede saber (a) el realized acumulado de los trades ya
    cerrados y (b) si hay posición abierta marcándola a cierre. equity_dia = realized_prev * ratio_dia.
    """
    if not trades:
        return 0.0, 1.0
    n = len(rows)
    # prefijo de retornos por trade: pre[k] = producto de px_out/px_in de los trades 0..k-1
    pre = [1.0] * (len(trades) + 1)
    for k, t in enumerate(trades):
        pre[k + 1] = pre[k] * (t['px_out'] / t['px_in'])
    # mapa día -> (indice_del_trade_activo, close/px_in); None si en efectivo
    active = [None] * n
    for ti, t in enumerate(trades):
        i0, i1, px_in = t['entry_i'], t['exit_i'], t['px_in']
        # posición abierta desde la entrada hasta el día previo a la salida (se marca a cierre)
        for j in range(i0, min(i1, n)):
            active[j] = (ti, rows[j]['c'] / px_in)
    eq = 1.0
    peak = 1.0
    dd = 0.0
    for j in range(n):
        a = active[j]
        if a is None:
            # en efectivo: equity = realized de todos los trades cerrados hasta este día
            # (los trades que ya terminaron antes de j)
            done = sum(1 for t in trades if t['exit_i'] < j)
            eq_j = pre[done]
        else:
            ti, ratio = a
            eq_j = pre[ti] * ratio   # realized previo * valor actual de la posición abierta
        peak = max(peak, eq_j)
        if peak > 0:
            dd = max(dd, (peak - eq_j) / peak * 100)
    return dd, eq


def run_strategy(strat, data, commission=COMMISSION):
    """data: {sym: rows}. Corre la estrategia en cada simbolo y agrega por simbolo.
    Wrapper sobre run_trades_detailed (unica fuente del loop)."""
    trades_per, _ = run_trades_detailed(strat, data, commission)
    per_sym = {}
    for sym, trades in trades_per.items():
        rows = data[sym]
        closes = [r['c'] for r in rows]
        wins = [t for t in trades if t['gross'] > 0]
        eq_g = eq_n = peak = 1.0; dd_exit_only = 0.0
        for t in trades:
            eq_g *= (1+t['gross']/100); eq_n *= (1+t['net']/100)
            peak = max(peak, eq_n); dd_exit_only = max(dd_exit_only, (peak-eq_n)/peak*100)
        # FIX P0-1: dd real mark-to-market diario (el anterior solo medía en fronteras de trade)
        dd_mtm, _ = _mtm_drawdown(rows, trades)
        bh = (closes[-1]/max(closes[30],1)-1)*100  # desde ~2005 o primer dato usable
        per_sym[sym] = dict(n=len(trades),
                            wr=100.0*len(wins)/len(trades) if trades else None,
                            ret_gross=(eq_g-1)*100, ret_net=(eq_n-1)*100, dd=dd_mtm, bh=bh,
                            dd_exit_only=round(dd_exit_only, 2),
                            avg=sum(t['gross'] for t in trades)/len(trades) if trades else 0.0,
                            open_pos=any(t['reason']=='OPEN' for t in trades))
    return per_sym

def sweep_missing_sl(strat, data, grid=(None,0.25,0.5,1.0,2.0,3.0,4.0,6.0)):
    """Si la estrategia no declara SL (como Scherman), barre el rango y reporta cada variante."""
    out = {}
    for g in grid:
        s = dict(strat)
        s['sl'] = None if g is None else {'mode':'pct','v':g}
        key = 'sinSL' if g is None else f"{g}"
        out[key] = run_strategy(s, data)
    return out

def oos_check(strat, data, split_year=2016):
    """In-sample antes de split_year, out-of-sample despues. Compara sin SL y con el SL declarado."""
    res = {}
    for tag, rows_map in _split(data, split_year).items():
        s = dict(strat)
        res[tag] = run_strategy(s, rows_map)
    return res

def _split(data, year):
    a = {k: [r for r in v if int(r['date'][:4]) <  year] for k,v in data.items()}
    b = {k: [r for r in v if int(r['date'][:4]) >= year] for k,v in data.items()}
    return {'IS': a, 'OOS': b}

def load_universe(symbols=("SPY","QQQ","DIA","IWM")):
    data = {}
    for s in symbols:
        p = os.path.join(DATA_DIR, f"{s}.csv")
        if os.path.exists(p): data[s] = load_csv(p)
    return data
