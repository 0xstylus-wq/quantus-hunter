#!/usr/bin/env python3
"""Genera leaderboard.html: resumen visual de cache/results.json + audit.json.
Orden y metricas identicos al leaderboard de texto (neto, media geometrica),
mas estado del auditoria (OK / REVISAR con motivos) y ratio vs buy&hold.

Uso: python3 report.py   -> escribe cache/leaderboard.html"""
import json, os, time

BASE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(BASE, 'cache', 'results.json')
AUDIT = os.path.join(BASE, 'cache', 'audit.json')
HTML = os.path.join(BASE, 'cache', 'leaderboard.html')

FLAG_LABELS = {
    'error': 'error al backtestear',
    'sin_trades': '0 trades: la regla nunca dispara',
    'pocas_ventas': '<30 operaciones (muestra chica)',
    'winrate_bajo': 'win rate < 45%',
    'oos_roto': 'positiva en total pero negativa OOS (2016+)',
}


def kind_label(kind):
    return {'catalog': 'catalogo', 'catalog_bb': 'catalogo BB',
            'catalog_bb2': 'catalogo BB2', 'web': 'hallazgo web/cola'}.get(kind, kind)


def main():
    results = json.load(open(RESULTS))
    audit = {}
    if os.path.exists(AUDIT):
        audit = json.load(open(AUDIT))

    rows = []
    for key, row in results.items():
        agg = row.get('agg') or {}
        a = audit.get(key) or {}
        net, bh = agg.get('ret_net'), agg.get('bh_avg')
        ratio = round(net / bh * 100, 1) if (net is not None and bh) else None
        rows.append(dict(
            key=key.replace('web:spec::', '').replace('web:', ''),
            full_key=key, kind=kind_label(row.get('kind', '')), url=row.get('url'),
            n=agg.get('n') or 0, wr=agg.get('wr'), gross=agg.get('ret_gross'),
            net=net, dd=agg.get('dd'), bh=bh, ratio=ratio,
            oos=(row.get('outsample') or {}).get('ret_net'),
            status=a.get('status', 'SIN_AUDITAR'), flags=a.get('flags', []),
        ))
    rows.sort(key=lambda r: -(r['net'] if r['net'] is not None else -1e9))

    n_ok = sum(1 for r in rows if r['status'] == 'OK')
    n_rev = sum(1 for r in rows if r['status'] == 'REVISAR')

    def fmt(v, suf='', w=1):
        return '—' if v is None else f"{v:,.{w}f}{suf}"

    trs = []
    for i, r in enumerate(rows, 1):
        cls = 'ok' if r['status'] == 'OK' else ('rev' if r['status'] == 'REVISAR' else 'na')
        flags = ', '.join(FLAG_LABELS.get(f, f) for f in r['flags']) or ''
        title = r['key'][:60]
        link = f'<a href="{r["url"]}" target="_blank" rel="noopener">{title}</a>' if r['url'] else title
        netc = 'pos' if (r['net'] or 0) > 0 else 'neg'
        oosc = 'pos' if (r['oos'] or 0) > 0 else ('neg' if r['oos'] is not None else '')
        trs.append(f"""<tr class="{cls}">
<td>{i}</td><td class="name">{link}<div class="sub">{r['kind']}</div></td>
<td class="num">{r['n']}</td><td class="num">{fmt(r['wr'], '%')}</td>
<td class="num">{fmt(r['gross'], '%')}</td><td class="num {netc}">{fmt(r['net'], '%')}</td>
<td class="num">{fmt(r['dd'], '%')}</td><td class="num">{fmt(r['oos'], '%', 1)}</td>
<td class="num dim">{fmt(r['bh'], '%', 0)}{f'<div class=sub>{r["ratio"]}%</div>' if r['ratio'] is not None else ''}</td>
<td><span class="badge {cls}">{r['status']}</span>{f'<div class="flags">{flags}</div>' if flags else ''}</td>
</tr>""")

    html = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>Hunting — Leaderboard auditado</title>
<style>
 body{{font-family:system-ui,-apple-system,sans-serif;background:#0f1115;color:#e6e9ef;margin:24px}}
 h1{{font-size:20px;margin-bottom:4px}} .meta{{color:#8b93a3;font-size:13px;margin-bottom:16px}}
 table{{border-collapse:collapse;width:100%;font-size:13.5px}}
 th,td{{padding:7px 10px;border-bottom:1px solid #232833;text-align:left;vertical-align:top}}
 th{{color:#8b93a3;font-weight:600;position:sticky;top:0;background:#0f1115}}
 td.num{{text-align:right;font-variant-numeric:tabular-nums}}
 .pos{{color:#4caf7d}} .neg{{color:#e05c5c}} .dim{{color:#9aa3b2}}
 tr.rev{{background:#1c1a12}} tr.na{{opacity:.6}}
 .name a{{color:#7ab8ff;text-decoration:none}} .sub{{font-size:11px;color:#6d7686;margin-top:2px}}
 .badge{{display:inline-block;padding:2px 9px;border-radius:10px;font-size:11.5px;font-weight:600}}
 .badge.ok{{background:#143423;color:#5fd48f}} .badge.rev{{background:#3d2f14;color:#e8b64c}}
 .badge.na{{background:#2a2f3a;color:#9aa3b2}}
 .flags{{font-size:11.5px;color:#c9a05a;margin-top:3px;max-width:260px}}
 .legend{{margin:14px 0;font-size:12.5px;color:#8b93a3;line-height:1.7}}
</style></head><body>
<h1>Hunting — Leaderboard auditado ({len(rows)} estrategias)</h1>
<div class="meta">Generado {time.strftime('%Y-%m-%d %H:%M')} · universo SPY/QQQ/DIA/IWM, daily, comision 5bps por lado · orden: rentabilidad neta acumulada (media geometrica por simbolo), identico al leaderboard de texto</div>
<div class="legend">OK {n_ok} · REVISAR {n_rev}<br>
Banderas: pocas ventas (&lt;30 ops) · win rate &lt;45% · OOS roto (positiva total, negativa 2016+) · sin trades.<br>
Col B&H: buy&amp;hold acumulado del mismo periodo (~2005→hoy). El apilado de pocas operaciones por simbolo compite con capital ocioso contra B&H full-time; el numerito debajo es la fraccion neta/B&amp;H, solo como referencia.</div>
<table>
<tr><th>#</th><th>Estrategia</th><th class="num">Ops</th><th class="num">Win%</th>
<th class="num">Bruto</th><th class="num">Neto</th><th class="num">MaxDD</th><th class="num">OOS 16+</th><th class="num">B&amp;H</th><th>Auditoria</th></tr>
{''.join(trs)}
</table></body></html>"""

    with open(HTML + '.tmp', 'w') as f:
        f.write(html)
    os.replace(HTML + '.tmp', HTML)
    print(f"escrito {HTML} ({len(rows)} filas, OK {n_ok}, REVISAR {n_rev})")


if __name__ == '__main__':
    main()
