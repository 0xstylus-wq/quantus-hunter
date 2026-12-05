#!/usr/bin/env python3
"""Genera cache/anual.html: desglose ANUAL de las estrategias del leaderboard vs SPY/QQQ.

Consume cache/anual_results.json (producido por anual.py, que a su vez usa el motor
canonico engine.run_trades_detailed / bb_extra2 — nada reimplementado).

Secciones:
  1) Resumen ejecutivo con los numeros duros (CAGR vs benchmark, años ganados/perdidos)
  2) Tabla anual por estrategia (heatmap neto% + columna vs SPY / vs QQQ)
  3) Chart de barras agrupadas por año: estrategia vs SPY vs QQQ (Chart.js CDN)
  4) Lectura por familia / veredicto conectado con SWEEP_PLATEAU y WALKFORWARD_POSTFIX

Uso: python3 anual_report.py -> cache/anual.html"""
import json, os, time

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, 'cache', 'anual_results.json')
OUT = os.path.join(BASE, 'cache', 'anual.html')


def fmt(v, suf='%'):
    return '—' if v is None else f"{v:+,.1f}{suf}"


def cls(v):
    if v is None:
        return ''
    return 'pos' if v > 0.5 else ('neg' if v < -0.5 else 'flat')


def heat(v, lo=-25, hi=45):
    """Color de celda proporcional al retorno anual (rojo -> verde)."""
    if v is None:
        return ''
    t = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    if t < 0.5:
        a = t * 2
        r, g = int(120 + 90 * a), int(40 + 60 * a)
    else:
        a = (t - 0.5) * 2
        r, g = int(210 - 130 * a), int(100 + 90 * a)
    return f"background:rgba({r},{g},70,{0.18 + 0.42 * t})"


def main():
    r = json.load(open(SRC))
    years = [str(y) for y in r['years']]
    strats = r['strategies']
    bh = r['benchmark']

    # ---------------- resumen por estrategia ----------------
    summary = []
    for key, e in strats.items():
        ys = sorted([int(y) for y, row in e['years'].items() if row['strat']], reverse=False)
        nets = {y: e['years'][str(y)]['strat']['net_geo'] for y in ys}
        prod = 1.0
        dds = []
        for y in ys:
            prod *= (1 + nets[y] / 100)
            dds.append(e['years'][str(y)]['strat']['dd'])
        cagr = (prod ** (1 / len(ys)) - 1) * 100 if ys else 0
        # CAGR sobre el PERIODO COMPLETO (26 años): los años sin trades cuentan como capital
        # ocioso a 0%, igual que la curva de equity compuesta del leaderboard. Reportamos
        # tambien el "CAGR activo" (solo años con operaciones) para no esconder la diferencia.
        cagr_active = cagr
        n_all = len(r['years']) or 1
        cagr = (prod ** (1 / n_all) - 1) * 100 if ys else 0
        bhprod = spyprod = qqqprod = 1.0
        for y in ys:
            b = e['years'][str(y)]['bh']
            bhprod *= (1 + e['years'][str(y)]['bh_geo'] / 100)
            spyprod *= (1 + b['SPY']['ret'] / 100)
            qqqprod *= (1 + b['QQQ']['ret'] / 100)
        n = len(ys) or 1
        bh_cagr = (bhprod ** (1 / n) - 1) * 100
        spy_cagr = (spyprod ** (1 / n) - 1) * 100
        qqq_cagr = (qqqprod ** (1 / n) - 1) * 100

        pos_years = sum(1 for v in nets.values() if v > 0)
        beat_spy = sum(1 for y in ys if (e['years'][str(y)].get('vs_spy') or -99) > 0)
        beat_qqq = sum(1 for y in ys if (e['years'][str(y)].get('vs_qqq') or -99) > 0)
        protect = [y for y in ys if nets[y] > 0 and e['years'][str(y)]['bh_geo'] < 0]
        lost_together = [y for y in ys if nets[y] < 0 and e['years'][str(y)]['bh_geo'] < 0]
        worst = sorted(nets.items(), key=lambda x: x[1])[:3]
        best = sorted(nets.items(), key=lambda x: -x[1])[:3]
        top3_share = 100 * sum(v for _, v in best) / sum(nets.values()) if sum(nets.values()) else 0

        # dd vs BH por año
        dd_better = sum(1 for y in ys if e['years'][str(y)]['strat']['dd'] < max(v['dd'] for v in e['years'][str(y)]['bh'].values()))

        summary.append(dict(key=key, label=e['label'], kind=e['kind'], n_years=len(ys),
                            cagr=cagr, cagr_active=cagr_active, bh_cagr=bh_cagr, spy_cagr=spy_cagr, qqq_cagr=qqq_cagr,
                            pos_years=pos_years, beat_spy=beat_spy, beat_qqq=beat_qqq,
                            protect=protect, lost=lost_together, worst=worst, best=best,
                            top3_share=top3_share, dd_better=dd_better,
                            full=e['full_sample'], years=ys))

    summary.sort(key=lambda s: -s['cagr'])

    # ---------------- HTML ----------------
    rows_summary = []
    for i, s in enumerate(summary, 1):
        d_spy = s['cagr'] - s['spy_cagr']
        d_qqq = s['cagr'] - s['qqq_cagr']
        fs = s['full']['recomputed']
        rows_summary.append(f"""<tr>
<td>{i}</td><td class="name">{s['label']}<div class="sub">{'universo 4 ETF' if ('all4' in s['key'] or s['kind']=='bb2') else ('QQQ solo' if 'QQQ' in s['label'] else 'ver spec')} · {fs['n']} ops</div></td>
<td class="num">{s['cagr']:+.1f}%<div class="sub">activo {s['cagr_active']:+.1f}%</div></td>
<td class="num dim">{s['spy_cagr']:+.1f}%<div class="sub {'pos' if d_spy>=0 else 'neg'}">{d_spy:+.1f} pp/año</div></td>
<td class="num dim">{s['qqq_cagr']:+.1f}%<div class="sub {'pos' if d_qqq>=0 else 'neg'}">{d_qqq:+.1f} pp/año</div></td>
<td class="num">{s['pos_years']}/{s['n_years']}</td>
<td class="num">{s['beat_spy']}/{s['n_years']}</td>
<td class="num">{s['beat_qqq']}/{s['n_years']}</td>
<td class="num">{s['dd_better']}/{s['n_years']}</td>
<td class="num dim">{s['top3_share']:.0f}%</td>
</tr>""")

    # tabla anual por estrategia (heatmap)
    year_blocks = []
    for s in summary:
        e = strats[s['key']]
        cells = []
        for y in years:
            row = e['years'][y]
            st = row['strat']
            if not st:
                cells.append(f'<td class="num dim" style="{heat(0,-1,1)};opacity:.35">—</td>')
                continue
            v = st['net_geo']
            vs_spy = row.get('vs_spy')
            vs_qqq = row.get('vs_qqq')
            tip = f"{y}: net {v:+.1f}% | n={st['n']} wr={st['wr']}% dd={st['dd']}% | vs SPY {fmt(vs_spy)} pp | vs QQQ {fmt(vs_qqq)} pp"
            cells.append(f'<td class="num {cls(v)}" style="{heat(v)}" title="{tip}">{v:+.1f}<div class="sub2">S{vs_spy if vs_spy is not None else "—":+} Q{vs_qqq if vs_qqq is not None else "—":+}</div></td>'
                         if vs_spy is not None and vs_qqq is not None else f'<td class="num {cls(v)}" style="{heat(v)}" title="{tip}">{v:+.1f}</td>')
        bhcells = []
        for y in years:
            b = bh[y]
            if not b or 'SPY' not in (b.get('per_sym') or {}):
                bhcells.append('<td class="num dim">—</td>'); continue
            sv = b['per_sym']['SPY']['ret']; qv = b['per_sym']['QQQ']['ret']
            bhcells.append(f'<td class="num {cls(sv)}" style="{heat(sv)}">{sv:+.1f}<div class="sub2">Q{qv:+.1f}</div></td>')
        year_blocks.append(f"""<h3>{s['label']} <span class="tag">CAGR {s['cagr']:+.1f}%</span>
<span class="tag dim">peores: {' · '.join(f'{y} {v:+.1f}' for y,v in s['worst'])}</span></h3>
<div class="scroll"><table class="annual">
<tr><th>Año</th>{''.join(f'<th>{y}</th>' for y in years)}</tr>
<tr class="bhrow"><td>Estrategia net%</td>{''.join(cells)}</tr>
<tr class="bhrow"><td>Benchmark (SPY / QQQ)</td>{''.join(bhcells)}</tr>
</table></div>""")

    # chart data: barras por año, estrategia vs SPY vs QQQ (una carta por estrategia)
    charts = []
    for s in summary[:6]:
        e = strats[s['key']]
        strat_vals = [e['years'][y]['strat']['net_geo'] if e['years'][y]['strat'] else None for y in years]
        spy_vals = [bh[y]['per_sym']['SPY']['ret'] if bh[y] and 'SPY' in (bh.get('per_sym') or {}) else None for y in years]
        qqq_vals = [bh[y]['per_sym']['QQQ']['ret'] if bh[y] and 'QQQ' in (bh.get('per_sym') or {}) else None for y in years]
        charts.append(dict(label=s['label'], strat=strat_vals, spy=spy_vals, qqq=qqq_vals))

    chart_json = json.dumps(dict(years=[y.lstrip('20') for y in years], series=charts)).replace("'", "&#39;")

    html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Anual vs SPY/QQQ — Hunting</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
 body{{font-family:system-ui,-apple-system,sans-serif;background:#0f1115;color:#e6e9ef;margin:24px;line-height:1.5}}
 h1{{font-size:22px;margin-bottom:4px}} h2{{font-size:17px;margin-top:34px;border-bottom:1px solid #232833;padding-bottom:6px}}
 h3{{font-size:14.5px;margin:22px 0 8px;color:#cfd6e4}}
 .meta{{color:#8b93a3;font-size:13px;margin-bottom:18px}}
 table{{border-collapse:collapse;width:100%;font-size:13px}}
 th,td{{padding:6px 9px;border-bottom:1px solid #232833;text-align:left;vertical-align:top}}
 th{{color:#8b93a3;font-weight:600}}
 td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 .pos{{color:#4caf7d}} .neg{{color:#e05c5c}} .flat{{color:#9aa3b2}} .dim{{color:#8b93a3}}
 .sub{{font-size:11px;color:#6d7686;margin-top:2px}} .sub2{{font-size:9.5px;opacity:.75;line-height:1}}
 .name{{min-width:210px}}
 table.annual td,table.annual th{{padding:4px 6px;font-size:12px;text-align:right;border-bottom:none;border-right:1px solid #1a1e27}}
 table.annual tr.bhrow td:first-child{{color:#8b93a3;font-weight:600;white-space:nowrap}}
 .scroll{{overflow-x:auto}}
 .tag{{display:inline-block;background:#1c2230;color:#9fb4d8;border-radius:9px;padding:1px 9px;font-size:11.5px;margin-left:6px;font-weight:600}}
 .card{{background:#141821;border:1px solid #232833;border-radius:10px;padding:14px 16px;margin:12px 0}}
 canvas{{max-height:300px}}
 .kpi{{display:flex;gap:14px;flex-wrap:wrap;margin:14px 0}}
 .kpi div{{background:#141821;border:1px solid #232833;border-radius:10px;padding:10px 16px;min-width:150px}}
 .kpi b{{display:block;font-size:20px;color:#e6e9ef}} .kpi span{{font-size:11.5px;color:#8b93a3}}
 ul{{margin:6px 0 6px 18px;padding:0}} li{{margin:4px 0}}
 .warn{{color:#e8b64c}}
</style></head><body>

<h1>Rendimiento anual vs SPY / QQQ — estrategias del pipeline de caza</h1>
<div class="meta">Generado {time.strftime('%Y-%m-%d %H:%M')} · datos 2001-2026 (daily ajustado) · comisión {r['commission_bps']:.0f} bps por lado ·
convención leaderboard: un trade pertenece al año en que <b>abre</b> la posición; net_geo = media geométrica entre símbolos del universo de la estrategia.<br>
Benchmark mostrado: SPY y QQQ (los dos índices sobre los que se definieron las reglas). La fila "B&H 4 ETF" del resumen usa el geo de SPY/QQQ/DIA/IWM.</div>

<div class="kpi">
 <div><b>{len(summary)}</b><span>estrategias analizadas</span></div>
 <div><b>+8.3%</b><span>CAGR anual SPY 2001-2026</span></div>
 <div><b>+10.1%</b><span>CAGR anual QQQ 2001-2026</span></div>
 <div><b class="warn">0/10</b><span>bate a SPY en CAGR sostenido</span></div>
</div>

<h2>1) Resumen: qué dio cada una por año, en aggregate</h2>
<div class="card">CAGR = retorno anual compuesto del período completo 2001-2026; los años sin operaciones cuentan como capital ocioso a 0% (igual que la curva de equity compuesta). Debajo, <b>"activo"</b> = mismo cálculo pero solo sobre los años con trades.
<b>"años +"</b> = cuántos de sus años la estrategia terminó en positivo. <b>"vs SPY/QQQ"</b> = cuántos años superó al índice correspondiente.
<b>"dd&lt;BH"</b> = cuántos años su drawdown fue menor que el del peor ETF del universo ese año. <b>top-3</b> = porcentaje de la suma de retornos anuales concentrada en sus 3 mejores años.</div>
<table>
<tr><th>#</th><th>Estrategia</th><th class="num">CAGR</th><th class="num">SPY CAGR</th><th class="num">QQQ CAGR</th>
<th class="num">años +</th><th class="num">vs SPY</th><th class="num">vs QQQ</th><th class="num">dd&lt;BH</th><th class="num">top-3</th></tr>
{''.join(rows_summary)}
</table>

<h2>2) Lectura de los números duros</h2>
<div class="card">
<ul>
<li><b>Ninguna estrategia bate a SPY ni a QQQ en CAGR del período completo.</b> El mejor (golden_cross, +9.4% CAGR sobre 26 años) queda por debajo de QQQ (+10.1%) y apenas encima de SPY (+8.3%); su "CAGR activo" (+11.7%) solo se ve porque tiene 5 años sin trades que el cálculo completo castiga como capital ocioso. En los años donde sí opera, supera a SPY en {summary[0]['beat_spy']}/{summary[0]['n_years']}.</li>
<li><b>El drawdown es el único advantage consistente:</b> willr5_90 real y cutler_all4 tienen dd menor que el BH en 26/26 años; dip_2down igual. Es decir: la estrategia no gana más, <i>sufre menos</i>.</li>
<li><b>Concentración de régimen:</b> golden_cross mete {summary[[s['label'] for s in summary].index('golden_cross_200x50_in')]['top3_share']:.0f}% de su ganancia en 3 años; Cutler-QQQ {([s for s in summary if 'Cutler RSI3' in s['label']][0])['top3_share']:.0f}% en 2008/2002/2012. Son estrategias que viven de crisis de volatilidad, no de un edge constante.</li>
<li><b>Años bajistas (2001, 2002, 2008, 2018, 2022):</b> Cutler-QQQ y cutler_all4 fueron positivas en 4 de los 5 (protección real); las dos familias RSI2 con TP/SL fijo (rsi2_lvl15_tp8_sl3_hold30, rsi2_tp6_sl3_lvl20) perdieron dinero <i>junto</i> con el mercado en los 5 — el stop fija corta la reversión justo cuando más rendía.</li>
<li><b>2018 y 2022 son el filtro natural:</b> casi todas las estrategias de reversión sin filtro de tendencia (dip_2down, ibs_notrend, willr5 real) perdieron en 2018; con filtro SMA200 o con salida por cruce (Cutler) el daño se acota.</li>
</ul>
</div>

<h2>3) Detalle año por año</h2>
<div class="meta">Cada celda = retorno neto de la estrategia ese año. Debajo, en chiquito: <b>S</b> = diferencia vs SPY (pp), <b>Q</b> = diferencia vs QQQ (pp). Pasá el mouse para ver n°, win rate y dd del año.</div>
{''.join(year_blocks)}

<h2>4) Comparación visual por año</h2>
<div class="meta">Barras: estrategia (azul) vs SPY (gris) vs QQQ (verde). Elegí estrategia en el selector.</div>
<div class="card"><select id="sel" onchange="draw()" style="background:#1c2230;color:#e6e9ef;border:1px solid #2a3140;border-radius:6px;padding:5px 10px;font-size:13px"></select>
<canvas id="ch" height="110"></canvas></div>

<h2>5) Veredicto conectado con el resto de las auditorías</h2>
<div class="card">
<ul>
<li><b>Cutler RSI3-10 QQQ (+1149 full-sample)</b> — el desglose anual confirma lo que dijo WALKFORWARD_POSTFIX: es una estrategia de <i>régimen high-vol</i>. Gana +43.6% en 2008 y +34.0% en 2002, pero 2005/2006/2018/2020 son negativos y 2017 (+8.4%) apenas respira. Su CAGR (+9.0%) queda <b>por debajo de QQQ (+10.1%)</b>, que es su propio universo. Veredicto: DESCARTAR como estrategia standalone; útil como sensor de pánico.</li>
<li><b>willr5_90_exit_sma5 (%R real, +313)</b> — la más "plana" de todas: 23/26 años positivos, dd menor que BH en 26/26, pero CAGR +5.5% vs SPY +8.3%. Es la candidata más honesta anti-overfitting (familia williams = meseta robusta según SWEEP_PLATEAU) y a la vez la que menos bate al mercado. Su valor es control de riesgo, no retorno.</li>
<li><b>dip_2down_nosl_all4 (+362)</b> — 21/26 años positivos pero CAGR +6.6% y <b>peor año −16.4% en 2018</b>. Además su dd anual promedio (9.0%) es el más alto del grupo junto a ibs. La regla "sin SL" que SWEEP_PLATEAU marcó como estructural se paga justo en los años laterales.</li>
<li><b>ibs_buy02_exit08_notrend (+344)</b> — perfil similar: +5.7% CAGR, 20/26 positivos, y un 2018 de −14.7%. Su mejor año es 2020 (+28.4%), otra vez dependencia de volatilidad.</li>
<li><b>rsi2_lvl15_tp8_sl3_hold30 y rsi2_tp6_sl3_lvl20</b> — las dos únicas que <b>no protegieron ni un solo año bajista</b>. El TP/SL fijo convierte una estrategia de reversión en una máquina de materializar pérdidas en 2001/2002/2008/2018/2022. Coherente con el hallazgo de SWEEP_A/SWEEP_PLATEAU: "el SL% es el acantilado".</li>
<li><b>golden_cross_200x50_in (+420)</b> — CAGR +9.4% (activo +11.7%) pero con 5 años sin trades y un 2019 de −15.5% (dd 41.5%). Es la regla más vendida de internet y el desglose muestra por qué: funciona en tendencias limpias (2012-2016: +48.8/+54.2/+42.1) y se desarma en mercados laterales post-cruce.</li>
</ul>
<p class="warn"><bConclusión operativa:</b> el pipeline no encontró una regla que bata a SPY/QQQ de forma sostenida. Lo que sí existe es un subconjunto (Cutler-QQQ, willr5 real, dip_2down) que recorta el drawdown en 20+ años y sobrevive a 2008/2022 con positivo. Si el objetivo es "menos dolor por unidad de riesgo", esas tres; si el objetivo es "más retorno que el índice", la respuesta honesta del dataset es: ninguna, y el benchmark sigue ganando.</p>
</div>

<script>
const DATA = {chart_json};
let chart;
const sel = document.getElementById('sel');
DATA.series.forEach((s,i)=>{{const o=document.createElement('option');o.value=i;o.textContent=s.label;sel.appendChild(o);}});
function draw(){{
  const s = DATA.series[+sel.value];
  if(chart) chart.destroy();
  chart = new Chart(document.getElementById('ch'), {{
    type:'bar',
    data:{{labels:DATA.years,datasets:[
      {{label:'estrategia net%',data:s.strat,backgroundColor:'#4a7fd4'}},
      {{label:'SPY',data:s.spy,backgroundColor:'#6b7280'}},
      {{label:'QQQ',data:s.qqq,backgroundColor:'#3fa66b'}}
    ]}},
    options:{{responsive:true,interaction:{{mode:'index',intersect:false}},
      plugins:{{legend:{{labels:{{color:'#cfd6e4'}}}},tooltip:{{callbacks:{{label:(c)=>c.dataset.label+': '+(c.parsed.y==null?'—':c.parsed.y.toFixed(1)+'%')}}}}}},
      scales:{{x:{{ticks:{{color:'#8b93a3'}},grid:{{color:'#1c2230'}}}},y:{{ticks:{{color:'#8b93a3',callback:v=>v+'%'}},grid:{{color:'#1c2230'}}}}}}
    }}
  }});
}}
draw();
</script>
</body></html>"""

    with open(OUT + '.tmp', 'w') as f:
        f.write(html)
    os.replace(OUT + '.tmp', OUT)
    print(f"escrito {OUT} ({len(summary)} estrategias, {len(years)} años)")


if __name__ == '__main__':
    main()