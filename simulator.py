#!/usr/bin/env python3
"""Genera cache/simulador.html: un playground interactivo para ENTENDER cada estrategia.

Para las 12 estrategias con spec declarativa completa (CATALOG + cola web) renderiza:
  - explicacion en castellano generada desde la spec (filtro/setup/entrada/salida/SL)
  - metricas del leaderboard + estado del audit (OK/REVISAR)
  - chart canvas de un simbolo elegido con: precio, SMA filtro, SMA de salida, RSI si aplica,
    marcas de compra/venta conectadas y los tramos ganadores/perdedores a la vista
  - curva de equity compuesta por trade vs buy&hold del mismo simbolo (capital 100% en posición)
  - tabla de trades con zoom: ventana +/-60 velas alrededor de cualquier operacion

Uso: python3 simulator.py   -> escribe cache/simulador.html"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy, sma, rsi  # noqa: E402
from catalog import CATALOG  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'cache', 'simulador.html')


# ---------- explicaciones en castellano desde la spec ----------
def explain(spec):
    p = []
    f = spec.get('filter')
    if f and f['kind'] == 'sma':
        p.append(f"<b>Régimen:</b> solo opera con el cierre por encima de la media móvil de {f['n']} días (compra en mercados alcistas; evita recibir cuchillos caídos como 2008).")
    s = spec['setup']
    k = s['kind']
    if k == 'lower_closes':
        p.append(f"<b>Disparo:</b> {s['k']} cierres consecutivos más bajos que el anterior: una mini-racha bajista dentro de un mercado alcista. Es la señal de sobreventa corta.")
    elif k == 'rsi_dip':
        p.append(f"<b>Disparo:</b> RSI de {s.get('n',14)} días cae por debajo de {s['level']}. Con período 2 el RSI es casi un contador de días rojos: <10 significa que los últimos ~2-3 cierres fueron fuertes caídas.")
    elif k == 'lowest_close':
        p.append(f"<b>Disparo:</b> el cierre está en el mínimo de los últimos {s.get('n',5)} días (comprar debilidad reciente).")
    elif k == 'range_position':
        p.append(f"<b>Disparo (IBS):</b> el cierre quedó pegado al mínimo del rango de {s.get('n',1)} día(s) — estadísticamente los días que cierran abajo del rango rebotan al día siguiente.")
    elif k == 'gap_down':
        p.append(f"<b>Disparo:</b> el mercado abre más de {s['pct']}% debajo del cierre anterior (shock nocturno); se compra esperando que el pánico revierta.")
    elif k == 'close_below_sma':
        p.append("<b>Disparo:</b> el cierre cae por debajo de la media corta (comprar la caída dentro del régimen alcista).")
    e = spec.get('entry', 'next_open')
    p.append("<b>Entrada:</b> a la apertura del día siguiente a la señal." if e != 'same_close'
             else "<b>Entrada:</b> al cierre mismo de la vela de señal.")
    x = spec['exit']
    if x['kind'] == 'above_sma':
        p.append(f"<b>Salida:</b> primer cierre por encima de la media de {x['n']} días (se cobra el rebote y se sale, sin adivinar techos).")
    elif x['kind'] == 'below_sma':
        p.append(f"<b>Salida:</b> cierre por debajo de la media de {x['n']} días.")
    elif x['kind'] == 'max_hold':
        p.append(f"<b>Salida:</b> a los {x.get('days')} días, gane o pierda (regla fija de mantención).")
    elif x['kind'] == 'tp_sl':
        tp = x.get('tp_pct'); mh = x.get('max_hold_days')
        frag = [f"toma ganancia si el precio sube {tp}% intradía"] if tp else []
        if mh: frag.append(f"cierra a los {mh} días si nada ocurre")
        p.append("<b>Salida:</b> " + "; ".join(frag) + ".")
    sl = spec.get('sl')
    if sl is None:
        p.append("<b>Stop loss:</b> ninguno — la posición sobrevive a la caída y espera el rebote (por eso el drawdown viene de las caídas largas, no de stops).")
    elif sl['mode'] == 'pct':
        p.append(f"<b>Stop loss:</b> orden de venta a −{sl['v']}% desde la entrada.")
    elif sl['mode'] in ('atr14',):
        p.append(f"<b>Stop loss:</b> {sl['mult']}x el ATR de 14 días (stop adaptado a la volatilidad del momento).")
    else:
        p.append(f"<b>Stop loss:</b> {sl['mult']}x volatilidad realizada.")
    if spec.get('leverage', 1) != 1:
        p.append(f"<b>Apalancamiento:</b> x{spec['leverage']}.")
    return "".join(p)


def chart_series(rows, spec, keep_extra=None):
    """prepara arrays para el canvas: fechas, cierre, sma filtro/salida, rsi.
    Decima x3 PERO conserva las velas donde ocurren trades (entry/exit) para que
    cada marca caiga exactamente sobre su fecha; keep_extra = indices extra."""
    closes = [r['c'] for r in rows]
    idxs = set(range(0, len(rows), 3))
    idxs.add(len(rows) - 1)   # ultima vela siempre
    if keep_extra:
        idxs |= set(keep_extra)
    keep = sorted(idxs)
    out = dict(dates=[rows[i]['date'] for i in keep], close=[closes[i] for i in keep])
    f = spec.get('filter')
    if f and f['kind'] == 'sma':
        sf = sma(closes, f['n'])
        out['sma_f'] = [sf[i] for i in keep]
    x = spec['exit']
    if x['kind'] in ('above_sma', 'below_sma'):
        sx = sma(closes, x['n'])
        out['sma_x'] = [sx[i] for i in keep]
    if spec['setup']['kind'] == 'rsi_dip':
        rr = rsi(closes, spec['setup'].get('n', 14))
        out['rsi'] = [rr[i] for i in keep]
    return out


def run_trades(spec, data):
    """CONSUME engine.run_trades_detailed (fuente unica del loop desde 2026-12-04).
    Devuelve (per_sym_trades, trade_idx) como antes, pero sin reimplementar el motor:
    los fixes del engine (gap-through, golden_cross, etc.) se propagan automaticamente."""
    from engine import run_trades_detailed
    per, marked = run_trades_detailed(spec, data)
    # adapter de formato: el HTML espera trades con entry/exit/reason/gross/net (ya los trae)
    return per, marked


def main():
    data = load_universe()
    results = json.load(open(os.path.join(BASE, 'cache', 'results.json')))
    audit = {}
    if os.path.exists(os.path.join(BASE, 'cache', 'audit.json')):
        audit = json.load(open(os.path.join(BASE, 'cache', 'audit.json')))

    # specs con explicacion + trades del motor (solo las declarativas engine-style)
    strats = []
    for name, spec in CATALOG.items():
        if 'kind_bb' in spec or 'kind_bb2' in spec:
            continue
        key = name
        if key not in results:
            continue
        strats.append((name, spec, key))
    q = json.load(open(os.path.join(BASE, 'cache', 'queue.json')))
    for k, v in q.items():
        if v.get('spec') and ('web:' + k[:60]) in results:
            strats.append((k.replace('spec::', ''), v['spec'], 'web:' + k[:60]))

    payload = {}
    for name, spec, key in strats:
        trades_all, tidx = run_trades(spec, data)   # loop fiel al motor, conserva fechas de entrada/salida
        charts = {sym: chart_series(data[sym], spec, keep_extra=tidx.get(sym)) for sym in trades_all}
        agg = results[key].get('agg') or {}
        payload[name] = dict(
            spec=spec, explain_html=explain(spec), key=key,
            agg=agg, audit=audit.get(key, {}),
            url=(q.get(k, {}) or {}).get('url') if key.startswith('web:') else None,
            charts={s: {kk: (vv if kk == 'dates' else [None if v is None else round(v, 4) for v in vv])
                        for kk, vv in c.items()} for s, c in charts.items()},
            trades={sym: t for sym, t in trades_all.items() if sym in charts})   # solo simbolos con chart

    html = TEMPLATE.replace('/*__DATA__*/', json.dumps(payload))
    with open(OUT + '.tmp', 'w') as f:
        f.write(html)
    os.replace(OUT + '.tmp', OUT)
    print(f"escrito {OUT} con {len(payload)} estrategias interactivas")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Hunting — Simulador de estrategias</title>
<style>
 body{font-family:system-ui,sans-serif;background:#0f1115;color:#e6e9ef;margin:0}
 header{padding:18px 24px;border-bottom:1px solid #232833;position:sticky;top:0;background:#0f1115;z-index:5}
 h1{font-size:19px;margin:0 0 6px} .meta{color:#8b93a3;font-size:12.5px}
 #wrap{display:flex;gap:0;height:calc(100vh - 74px)}
 #side{width:300px;overflow-y:auto;border-right:1px solid #232833;padding:10px}
 .item{padding:9px 12px;border-radius:8px;cursor:pointer;font-size:13.5px;margin-bottom:4px;border:1px solid transparent}
 .item:hover{background:#171b22} .item.sel{background:#1b2430;border-color:#2f6fb0}
 .item .st{font-size:10.5px;font-weight:700;padding:1px 7px;border-radius:9px;margin-left:6px}
 .ok{background:#143423;color:#5fd48f}.rev{background:#3d2f14;color:#e8b64c}
 #main{flex:1;overflow-y:auto;padding:18px 22px}
 h2{font-size:17px;margin:0 0 4px} .src a{color:#7ab8ff;font-size:12px}
 .cards{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
 .card{background:#161a21;border:1px solid #232833;border-radius:9px;padding:8px 14px;min-width:90px}
 .card b{display:block;font-size:17px}.card span{font-size:11px;color:#8b93a3}
 .expl{background:#151a22;border-left:3px solid #2f6fb0;padding:10px 14px;font-size:13.5px;line-height:1.65;max-width:860px;margin-bottom:14px}
 .expl b{color:#9ecbff}
 .row{display:flex;gap:8px;align-items:center;margin:8px 0;flex-wrap:wrap}
 select,button{background:#1b212b;color:#e6e9ef;border:1px solid #303845;border-radius:7px;padding:6px 10px;font-size:13px}
 canvas{background:#12151b;border:1px solid #232833;border-radius:9px;display:block;width:100%}
 .legend{font-size:12px;color:#8b93a3;margin:6px 0}
 .lg i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:4px;border-radius:2px}
 table{border-collapse:collapse;font-size:12.5px;margin-top:10px;width:100%;max-width:900px}
 th,td{padding:5px 9px;border-bottom:1px solid #1f242e;text-align:right}th{color:#8b93a3;position:sticky;top:0;background:#0f1115}
 td.l{text-align:left}.pos{color:#4caf7d}.neg{color:#e05c5c}tr:hover td{background:#161b23;cursor:pointer}
 .hint{font-size:12px;color:#8b93a3;margin-top:4px}
</style></head><body>
<header><h1>Hunting — Simulador de estrategias</h1>
<div class="meta">Elegí una estrategia a la izquierda. El chart muestra TODA su historia con cada compra (▲ verde) y venta (▼ rojo); hacé click en cualquier trade de la tabla para hacer zoom ±60 velas y ver exactamente qué disparó la señal.</div></header>
<div id="wrap"><div id="side"></div><div id="main">Elegí una estrategia…</div></div>
<script>
const D = /*__DATA__*/;
const names = Object.keys(D).sort((a,b)=>((D[b].agg.ret_net||0)-(D[a].agg.ret_net||0)));
let sel=null, sym='SPY';

function fmt(v,s='',w=1){return v==null?'—':v.toLocaleString('es',{minimumFractionDigits:w,maximumFractionDigits:w})+s}
const COL={close:'#dfe5ee', sma_f:'#e8b64c', sma_x:'#7ab8ff', rsi:'#c58af9'};
// fecha exacta -> indice del array decimado (bisqueda binaria); -1 si no esta
function findIdx(dates, d){let lo=0,hi=dates.length-1;
  while(lo<=hi){const m=(lo+hi)>>1;if(dates[m]===d)return m;if(dates[m]<d)lo=m+1;else hi=m-1}return -1;}

function drawChart(cv, ch, trades, zoom){
  const dpr=devicePixelRatio||1, W=cv.clientWidth, H=300;
  cv.width=W*dpr; cv.height=H*dpr; const g=cv.getContext('2d'); g.scale(dpr,dpr);
  let i0=0, i1=ch.close.length-1;
  if(zoom){const c=findIdx(ch.dates,zoom);if(c>=0){i0=Math.max(0,c-30);i1=Math.min(ch.close.length-1,c+30);}}
  const sl=ch.close.slice(i0,i1+1).filter(v=>v>0);
  let lo=Math.min(...sl), hi=Math.max(...sl); const pad=(hi-lo)*.08; lo-=pad; hi+=pad;
  const X=i=>(i-i0)/(i1-i0)*(W-60)+50, Y=v=>H-24-(v-lo)/(hi-lo)*(H-44);
  g.strokeStyle='#232833';g.fillStyle='#8b93a3';g.font='10.5px sans-serif';
  for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4;g.beginPath();g.moveTo(50,Y(v));g.lineTo(W-12,Y(v));g.stroke();g.fillText('$'+v.toFixed(0),6,Y(v)+3);}
  const nlab=Math.min(8,i1-i0); for(let k=0;k<=nlab;k++){const i=Math.round(i0+(i1-i0)*k/nlab); g.fillText(ch.dates[i],X(i)-24,H-9);}
  function line(arr,col,wid,dash){g.strokeStyle=col;g.lineWidth=wid;g.setLineDash(dash||[]);g.beginPath();let st=false;
    for(let i=i0;i<=i1;i++){const v=arr[i];if(v==null){st=false;continue}if(!st){g.moveTo(X(i),Y(v));st=true}else g.lineTo(X(i),Y(v))}g.stroke();g.setLineDash([]);}
  if(ch.sma_f)line(ch.sma_f,COL.sma_f,1.2);
  if(ch.sma_x)line(ch.sma_x,COL.sma_x,1.2,[5,4]);
  line(ch.close,COL.close,1.6);
  for(const t of trades){const ei=findIdx(ch.dates,t.entry), xi=findIdx(ch.dates,t.exit);
    if(ei<0||xi<0)continue;
    g.fillStyle=t.net>0?'#4caf7d':'#e05c5c';
    g.beginPath();g.moveTo(X(ei),Y(ch.close[ei])-6);g.lineTo(X(ei)-4,Y(ch.close[ei])-13);g.lineTo(X(ei)+4,Y(ch.close[ei])-13);g.fill(); // ▲ compra
    if(xi<=i1){g.beginPath();g.moveTo(X(xi),Y(ch.close[xi])+6);g.lineTo(X(xi)-4,Y(ch.close[xi])+13);g.lineTo(X(xi)+4,Y(ch.close[xi])+13);g.fill();} // ▼ venta
    g.strokeStyle=t.net>0?'#2e7d52':'#8f3a3a';g.lineWidth=1;g.setLineDash([3,3]);
    g.beginPath();g.moveTo(X(ei),Y(ch.close[ei]));if(xi<=i1)g.lineTo(X(xi),Y(ch.close[xi]));g.stroke();g.setLineDash([]);}
  if(zoom){g.fillStyle='#e8b64c';g.fillText('zoom: '+ch.dates[i0]+' → '+ch.dates[i1],W-230,14);g.strokeStyle='#7ab8ff';}
}

function drawEquity(cv,trades,ch){
  const dpr=devicePixelRatio||1,W=cv.clientWidth,H=210;cv.width=W*dpr;cv.height=H*dpr;const g=cv.getContext('2d');g.scale(dpr,dpr);
  // equity de la estrategia (compuesto por trade, capital siempre en posicion) vs B&H del mismo tramo
  let eq=[{x:ch.dates[0],v:1}],bh=ch.close[0];
  for(const t of trades){const p=eq[eq.length-1];eq.push({x:t.entry,v:p.v});eq.push({x:t.exit,v:p.v*(1+t.net/100)});}
  const all=eq.map(p=>p.v);let lo=Math.min(...all, (ch.close[ch.close.length-1]/bh)), hi=Math.max(...all,(ch.close[ch.close.length-1]/bh));
  const pad=(hi-lo)*.06;lo-=pad;hi+=pad;
  const idx=d=>findIdx(ch.dates,d);
  const X=i=>50+i/(ch.dates.length-1)*(W-62), Y=v=>H-24-(v-lo)/(hi-lo)*(H-44);
  g.strokeStyle='#232833';g.fillStyle='#8b93a3';g.font='10.5px sans-serif';
  for(let k=0;k<=3;k++){const v=lo+(hi-lo)*k/3;g.beginPath();g.moveTo(50,Y(v));g.lineTo(W-12,Y(v));g.stroke();g.fillText(((v-1)*100).toFixed(0)+'%',6,Y(v)+3);}
  g.strokeStyle='#e8b64c';g.lineWidth=1.2;g.beginPath();let st=false;
  ch.close.forEach((c,i)=>{const v=c/bh;if(!st){g.moveTo(X(i),Y(v));st=true}else g.lineTo(X(i),Y(v))});g.stroke(); // B&H
  g.strokeStyle='#4caf7d';g.lineWidth=1.8;g.beginPath();st=false;
  for(const p of eq){const i=idx(p.x);if(i<0)continue;if(!st){g.moveTo(X(i),Y(p.v));st=true}else g.lineTo(X(i),Y(p.v))}g.stroke(); // estrategia
}

function render(){
  const s=D[sel], m=document.getElementById('main');
  if(sym && !(sym in s.charts)) sym=Object.keys(s.charts)[0];
  const a=s.agg, au=s.audit||s.audit;
  m.innerHTML=`<h2>${sel}</h2>
   <div class="src">${s.url?`<a href="${s.url}" target="_blank">fuente original ↗</a>`:'catalogo curado'}</div>
   <div class="cards">
    <div class="card"><b>${fmt(a.n)}</b><span>operaciones</span></div>
    <div class="card"><b>${fmt(a.wr,'%')}</b><span>win rate</span></div>
    <div class="card"><b style="color:${a.ret_net>0?'#4caf7d':'#e05c5c'}">${fmt(a.ret_net,'%')}</b><span>neto acumulado*</span></div>
    <div class="card"><b>${fmt(a.dd,'%')}</b><span>max drawdown</span></div>
    <div class="card"><b style="color:${(s.audit||{}).status==='OK'?'#5fd48f':'#e8b64c'}">${(s.audit&&s.audit.status)||'—'}</b><span>auditoria</span></div>
   </div>
   <div class="expl">${s.explain_html}
    <div class="hint">*cada trade aplica al 100% del capital y se compone; entre trades el capital queda en cash (por eso no es comparable cara a cara con buy&hold).</div></div>
   <div class="row"><label>símbolo</label><select id="sym">${Object.keys(s.charts).map(k=>`<option ${k===sym?'selected':''}>${k}</option>`).join('')}</select>
     <button id="reset">zoom completo</button></div>
   <canvas id="ch1"></canvas>
   <div class="legend"><span class="lg"><i style="background:${COL.close}"></i>cierre</span>&nbsp;
    ${s.spec.filter?`<span class="lg"><i style="background:${COL.sma_f}"></i>SMA${s.spec.filter.n} (régimen)</span>&nbsp;`:''}
    ${['above_sma','below_sma'].includes(s.spec.exit.kind)?`<span class="lg"><i style="background:${COL.sma_x}"></i>SMA${s.spec.exit.n} (salida)</span>&nbsp;`:''}
    <span class="lg">▲ compra · ▼ venta · línea punteada = posición abierta (verde ganadora / roja perdedora)</span></div>
   ${s.charts[sym].rsi?`<canvas id="ch2" style="height:110px"></canvas><div class="legend"><span class="lg"><i style="background:${COL.rsi}"></i>RSI(${s.spec.setup.n||14}) — el disparo ocurre cuando baja de ${s.spec.setup.level}</span></div>`:''}
   <h3 style="margin:16px 0 2px;font-size:14px">Equity compuesto vs buy&hold (${sym})</h3>
   <canvas id="ch3"></canvas><div class="legend"><span class="lg"><i style="background:#4caf7d"></i>estrategia (neta)</span>&nbsp;<span class="lg"><i style="background:#e8b64c"></i>buy&hold</span></div>
   <h3 style="margin:16px 0 2px;font-size:14px">Trades (${s.trades[sym].length}) — click para zoom</h3>
   <table id="tr"><tr><th class="l">compra</th><th class="l">venta</th><th>días aprox</th><th>P&L neto %</th><th class="l">motivo salida</th></tr>
    ${s.trades[sym].map(t=>`<tr data-e="${t.entry}"><td class="l">${t.entry}</td><td class="l">${t.exit}</td><td></td><td class="${t.net>0?'pos':'neg'}">${fmt(t.net,'%',2)}</td><td class="l">${{SL:'stop loss',TP:'take profit',EXIT:'cruce de media',TIME:'plazo fijo',OPEN:'sigue abierta'}[t.reason]||t.reason}</td></tr>`).join('')}
   </table>`;
  const ch=s.charts[sym], trs=s.trades[sym];
  function paint(zoom){drawChart(document.getElementById('ch1'),ch,trs,zoom);
    if(ch.rsi){const cv=document.getElementById('ch2');const dpr=devicePixelRatio||1,W=cv.clientWidth,H=110;cv.width=W*dpr;cv.height=H*dpr;const g=cv.getContext('2d');g.scale(dpr,dpr);
      const X=i=>50+i/(ch.dates.length-1)*(W-62),Y=v=>H-14-v/100*(H-24);
      g.strokeStyle='#232833';for(const lv of[0,30,70,100]){g.beginPath();g.moveTo(50,Y(lv));g.lineTo(W-12,Y(lv));g.stroke()}
      g.fillStyle='#8b93a3';g.font='10px sans-serif';g.fillText('70',28,Y(70)+3);g.fillText(s.spec.setup.level||'',24,Y(s.spec.setup.level||50)+3);
      g.strokeStyle=COL.rsi;g.lineWidth=1.3;g.beginPath();let st=false;ch.rsi.forEach((v,i)=>{if(v==null){st=false;return}if(!st){g.moveTo(X(i),Y(v));st=true}else g.lineTo(X(i),Y(v))});g.stroke();}}
  paint(null); drawEquity(document.getElementById('ch3'),trs,ch);
  document.querySelectorAll('#tr tr[data-e]').forEach(r=>r.onclick=()=>{paint(r.dataset.e);document.getElementById('ch1').scrollIntoView({behavior:'smooth',block:'center'})});
  document.getElementById('reset').onclick=()=>paint(null);
  document.getElementById('sym').onchange=e=>{sym=e.target.value;render()};
}

const side=document.getElementById('side');
names.forEach(n=>{const d=D[n],st=(d.audit||{}).status||'—';
  const el=document.createElement('div');el.className='item';el.dataset.n=n;
  el.innerHTML=`${n}<span class="st ${st==='OK'?'ok':st==='REVISAR'?'rev':''}">${st}</span><div style="font-size:11px;color:#8b93a3">neto ${fmt(d.agg.ret_net,'%')} · wr ${fmt(d.agg.wr,'%')} · n=${d.agg.n}</div>`;
  el.onclick=()=>{document.querySelectorAll('.item').forEach(x=>x.classList.remove('sel'));el.classList.add('sel');sel=n;sym='SPY';render()};
  side.appendChild(el);});
names.length&&(side.firstChild.click());
</script></body></html>"""

if __name__ == '__main__':
    main()
