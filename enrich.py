#!/usr/bin/env python3
"""Enriquece cache/queue.json con el texto completo de los hallazgos pendientes.

Fuentes de cuerpo (en orden):
  reddit   -> pullpush.io ?ids=<base36 del post id>: trae selftext + num_comments
              y un bano de comentarios top, donde suelen estar las precisiones
              de la regla ("exit es al toque", "usar adj close", etc).
  x        -> FxTwitter api.fxtwitter.com/status/<id> (funciona desde este host)

Reglas anti-bloqueo verificadas en vivo:
  - pullpush castiga rafagas (429): max ~1-2 posts por corrida, sleep largo entre ids.
  - el primer fetch suele expirar a los 10s con consulta pesada -> retry con timeout mayor.

Uso: python3 enrich.py [--limit N]   (default 6 posts por corrida)
Items marcados status='enriched' no se repiten; body='' marca fuente agotada."""
import json, os, re, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from discover import get, load_queue, save_queue  # noqa: E402


def reddit_id(url):
    m = re.search(r'/comments/([a-z0-9]{6,8})', url or '')
    return m.group(1) if m else None


def x_id(url):
    m = re.search(r'/status/(\d+)', url or '')
    return m.group(1) if m else None


def pullpush_ids(ids):
    """GET ?ids=t3_xxx,... -> {id: post}. Retry con timeout creciente; None en 429.
    FIX 2026-12-04: los timeouts de pullpush son intermitentes desde datacenter 
    (verificado: 1 de 2 exitoso). Agotar retries con sleep antes de devolver {} para
    no perder items buenos por un timeout transitorio."""
    url = "https://api.pullpush.io/reddit/search/submission/?ids=" + ",".join("t3_" + i for i in ids)
    for intento, tmo in enumerate((10, 30, 60, 90)):
        try:
            data = json.loads(get(url, timeout=tmo)).get('data', [])
            return {p.get('id'): p for p in data}
        except Exception as e:
            if '429' in str(e) or 'HTTP Error 429' in str(e):
                return None
            if intento < 3:
                time.sleep(5 + intento * 5)   # backoff creciente entre reintentos
    return {}


def pullpush_comments(pid, limit=6):
    """comentarios top del post (cuerpo + score), para captar precisiones de la regla."""
    url = f"https://api.pullpush.io/reddit/search/comment/?link_id=t3_{pid}&size={limit}"
    for tmo in (10, 30):
        try:
            data = json.loads(get(url, timeout=tmo)).get('data', [])
            data.sort(key=lambda c: -(c.get('score') or 0))
            return [f"[{c.get('score')}pts] {(c.get('body') or '')[:500]}" for c in data[:limit]]
        except Exception as e:
            if '429' in str(e):
                return []
            time.sleep(1.5)
    return []


def fxtweet(tid):
    try:
        j = json.loads(get(f"https://api.fxtwitter.com/status/{tid}", timeout=15))
        t = (j.get('tweet') or {})
        parts = [t.get('text') or '']
        q = t.get('quote')
        if q:
            parts.append("[quote] " + (q.get('text') or ''))
        return "\n".join(parts)[:6000], int(t.get('likes') or 0), int((t.get('views') or 0) // 100)
    except Exception as e:
        print("  fx ERR", tid, str(e)[:60])
        return None, 0, 0


def main(argv=None):
    argv = sys.argv if argv is None else argv
    limit = int(argv[argv.index('--limit') + 1]) if '--limit' in argv else 6
    q = load_queue()

    def rank(kv):
        v = kv[1]
        has_id = reddit_id(v['url']) or x_id(v['url'])
        return (v.get('score') or 0) if has_id else -1

    pend = sorted(((k, v) for k, v in q.items()
                   if not v.get('spec') and v.get('status') != 'enriched'
                   and len(v.get('body') or '') < 300), key=rank, reverse=True)
    print(f"pendientes de enriquecer: {len(pend)} (top {limit} por corrida)")

    # reddit: agrupar ids para pedirlos en una sola llamada ?ids=
    red = [(k, v, reddit_id(v['url'])) for k, v in pend if reddit_id(v['url'])][:3]
    if red:
        got = pullpush_ids([pid for _, _, pid in red])
        rl = got is None          # 429 -> reintentar proxima corrida
        for key, v, pid in (red if not rl else []):
            p = (got or {}).get(pid)
            if not p or (p.get('score') or 0) < 25:
                continue   # post viejo fuera del indice o de traccion baja: no gastar comentarios
            body = (p.get('selftext') or '')[:6000]
            time.sleep(3.0)   # pullpush delicado con rafagas
            coms = pullpush_comments(pid)
            v['body'] = body + ("\n\n--- comentarios top ---\n" + "\n".join(coms) if coms else "")
            v['pop'] = max(v.get('pop') or 0, p.get('score') or 0, (p.get('num_comments') or 0))
            print(f"  reddit ok pop={v['pop']} body={len(v['body'])} | {(v['title'] or '')[:56]}")
        if rl:
            print("  pullpush 429: reddit se reintenta la proxima corrida")

    # x: un tweet por corrida via FxTwitter (barato y confiable)
    xt = [(k, v, x_id(v['url'])) for k, v in pend if x_id(v['url'])][:1]
    for key, v, tid in xt:
        body, likes, views = fxtweet(tid)
        if body:
            v['body'] = body
            v['pop'] = max(v.get('pop') or 0, likes, views)
            print(f"  x ok pop={v['pop']} body={len(body)} | {(v['title'] or '')[:56]}")

    for k, v in pend:
        if q[k].get('body'):
            q[k]['status'] = 'enriched'   # ya tiene cuerpo: listo para extraccion de spec
    save_queue(q)
    n_body = sum(1 for v in q.values() if not v.get('spec') and len(v.get('body') or '') >= 300)
    print(f"cola: {len(q)} items | pendientes con cuerpo util: {n_body}")


if __name__ == '__main__':
    main()
