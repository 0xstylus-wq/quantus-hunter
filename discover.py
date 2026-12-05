#!/usr/bin/env python3
"""Capa de descubrimiento: barre fuentes del web buscando estrategias de trading,
extrae candidatos a reglas y los encola para backtest.

Fuentes (todas accesibles sin API key):
  - HN Algolia (busqueda full-text)
  - Reddit via pullpush.io (archivista comunitario; el .json directo de reddit
    esta bloqueado desde este host. El indice llega con semanas de retraso pero
    sirve para descubrimiento historico de hilos con backtests publicados)
  - X/Twitter via x-tweet-fetcher (vendor/x-tweet-fetcher, backend Nitter con
    instancias vivas + fallback FxTwitter; sin login ni API key)
  - arXiv API (papers de trading rules / backtest)
  - QuantConnect forum RSS
  - DuckDuckGo lite + html (queries semilla)
  - quantifiedstrategies.com RSS (catalogo de estrategias nombradas)

Uso: python3 discover.py            # una pasada completa, escribe cache/queue.json
     python3 discover.py --rounds 5 # cinco pasadas con sleep entre rondas
"""
import json, os, re, sys, time, urllib.parse, urllib.request, urllib.error

BASE = os.path.dirname(os.path.abspath(__file__))

# x-tweet-fetcher (repo vendorizado; no esta en PyPI). Debe importarse ANTES de
# cualquier uso de Router y fija las instancias Nitter vivas verificadas a mano.
VENDOR = os.path.join(BASE, 'vendor', 'x-tweet-fetcher', 'src')
if VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

NITTER_INSTANCES = ",".join((
    "https://nitter.mie.foundation",
    "https://shitter.thepixora.com",
    "https://nitter.catsarch.com",
))
os.environ.setdefault("XTF_NITTER", NITTER_INSTANCES)
CACHE = os.path.join(BASE, 'cache')
os.makedirs(CACHE, exist_ok=True)
QUEUE = os.path.join(CACHE, 'queue.json')
SEEN = os.path.join(CACHE, 'seen_urls.txt')

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}

# palabras que sugieren una regla accionable
RULE_WORDS = re.compile(
    r"\b(buy|sell|entry|exit|stop.?loss|target|backtest|backtested|crossover|moving average|"
    r"sma|ema|rsi|macd|momentum|mean.reversion|reversion to the mean|pullback|breakout|"
    r"strateg|system|rule|signal)\b", re.I)

QUERIES = [
    "best moving average crossover strategy backtest SPY results",
    "RSI 2 period strategy Larry Connors backtest",
    "buy the dip three down days strategy win rate",
    "weekly momentum rotation ETF strategy backtest annual return",
    "golden cross death cross strategy historical performance S&P 500",
    "end of day mean reversion SPY intraday close open strategy",
    "dollar cost averaging vs buy and hold dip buying backtest",
    "pairs trading long only ETF rule based strategy",
    "sector rotation dual momentum ETF strategy returns",
    "Bollinger band mean reversion index fund strategy win rate",
    "MACD crossover S&P 500 ETF historical results percent profitable",
    "iron condor SPY systematic income annual return probability profit",
    "strangle selling VIX filter backtest statistics",
    "trading rules that beat buy and hold academic study",
    "turtle trading breakout system performance stocks today",
    "Connors RSI 2 strategy success rate since 1950",
    "hold overnight vs sell at close S&P ETF results",
    "rebalancing frequency portfolio returns Vanguard study",
    "buy and hold versus market timing percentage of days missed",
    "low volatility factor SPY DIA IWM backtest annualized",
]

HN_TERMS = [
    "moving average crossover strategy returns",
    "RSI oversold mean reversion backtest",
    "momentum rotation ETF strategy",
    "buy the dip strategy backtest",
    "golden cross strategy performance",
    "Bollinger bands strategy results",
    "MACD strategy historical performance",
    "trading strategy win rate S&P 500",
    "value averaging vs dollar cost averaging returns",
    "constant proportion portfolio insurance rebalancing rule",
    "trend following long only equities drawdown",
    "overnight return close open gap strategy equity index",
    "turtle trading rules breakout performance",
    "dual momentum ETF asset allocation returns",
    "pair trade long only sector rotation backtest",
    "end of day sell the close buy the open strategy",
    "turnaround tuesday weekly reversal effect stocks",
    "January effect seasonal strategy index fund",
    "low volatility anomaly ETF factor performance",
    "buy write covered call index returns history",
]

REDDIT_TERMS = [
    '"moving average" backtest results',
    '"RSI" "backtest" win rate',
    '"golden cross" S&P 500 performance',
    '"buy the dip" "down days"',
    '"Bollinger band" mean reversion ETF',
    '"momentum" strategy returns backtested',
]

REDDIT_SUBS = ["algotrading", "QuantTrading", "Daytrading"]

# estado de pullpush entre rondas: cooldown tras 429 + rotacion round-robin de
# (sub, termino) para no castigar siempre la misma combinacion
REDDIT_STATE = os.path.join(CACHE, 'reddit_state.json')


def load_reddit_state():
    st = dict(cooldown_until=0, sub_i=0, term_i=0)
    if os.path.exists(REDDIT_STATE):
        try:
            st.update(json.load(open(REDDIT_STATE)))
        except Exception:
            pass
    return st


def save_reddit_state(st):
    tmp = REDDIT_STATE + ".tmp"
    json.dump(st, open(tmp, 'w'))
    os.replace(tmp, REDDIT_STATE)

X_TERMS = [
    'from:QuantConnect backtest',
    '"backtested" "win rate" strategy',
    '"moving average crossover" backtest results',
    '"RSI(2)" OR "RSI 2" Connors backtest',
    '"buy the dip" three down days backtest',
    'golden cross S&P 500 backtest annualized',
    'Bollinger band mean reversion backtest ETF',
]

# terminos que ya se barrió sin resultados: no repetirlos cada ronda (Nitter es caro)
X_DEAD = os.path.join(CACHE, 'x_dead_terms.txt')


def load_x_dead():
    if os.path.exists(X_DEAD):
        return set(open(X_DEAD).read().split("\n"))
    return set()


def save_x_dead(s):
    with open(X_DEAD, 'w') as f:
        f.write("\n".join(sorted(s)))

SEED_SITEMAP = "https://www.quantifiedstrategies.com/feeds/posts/default?alt=rss&max-results=500"


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'replace')


def load_seen():
    if os.path.exists(SEEN):
        return set(open(SEEN).read().split())
    return set()


def save_seen(seen):
    with open(SEEN, 'w') as f:
        f.write("\n".join(sorted(seen)))


def load_queue():
    if os.path.exists(QUEUE):
        try:
            return json.load(open(QUEUE))
        except Exception:
            pass
    return {}


def save_queue(q):
    tmp = QUEUE + ".tmp"
    json.dump(q, open(tmp, 'w'), indent=1)
    os.replace(tmp, QUEUE)


def score(title, snippet, source, pop=None):
    """Traction heuristic: popularidad (votes/views/mentions) x densidad de reglas."""
    text = f"{title} {snippet}"
    hits = len(RULE_WORDS.findall(text))
    base = {'arxiv': 1.5, 'quantconnect': 1.2, 'reddit': 0.9, 'hn': 1.0, 'qs': 1.3,
            'ddg': 0.8, 'x': 1.1, 'youtube': 0.9}[source]
    popf = (1 + (pop or 0) / 50.0) if source in ('reddit', 'hn', 'x', 'youtube') else 1.0
    return round(base * hits * popf, 2)


def add(q, seen, url, title, snippet, source, pop=None, body=None):
    url = url.strip()
    if not url or url in seen:
        return False
    sc = score(title or '', snippet or '', source, pop)
    if sc < 3:
        return False
    key = re.sub(r'https?://', '', url).split('?')[0][:180]
    q[key] = dict(url=url, title=(title or '')[:200], snippet=(snippet or '')[:400],
                  body=(body or '')[:6000],   # texto completo (selftext) para extraer la spec
                  source=source, pop=pop, score=sc, status='pending', ts=int(time.time()))
    seen.add(url)
    return True


# ---------------- fuentes ----------------

def src_hn(q, seen):
    for term in HN_TERMS:
        try:
            j = json.loads(get("https://hn.algolia.com/api/v1/search?query=" + urllib.parse.quote(term) + "&tags=story&hitsPerPage=30"))
            for h in j.get('hits', []):
                add(q, seen, h.get('url') or f"https://news.ycombinator.com/item?id={h['objectID']}",
                    h.get('title'), (h.get('story_text') or '')[:400], 'hn', pop=h.get('points'))
        except Exception as e:
            print("  hn ERR", term, e)
        time.sleep(0.7)


def src_reddit(q, seen):
    """Reddit via pullpush.io (archivista comunitario). Sin API key.
    El .json directo de reddit.com esta 403 desde este host; pullpush responde
    pero es lento y tiene rate-limit agresivo (429).

    Resiliencia (dic-2026): max 1 consulta por ronda + cooldown persistido en
    cache/reddit_state.json: tras un 429 se pausan TODAS las rondas hasta que
    pasa la ventana del limiter, y cada ronda consume la siguiente combinacion
    (subreddit, termino) en rotación round-robin. Así el budget de pullpush se
    reparte entre muchas pasadas del hunter en vez de agotarse en una sola.

    Verificado en vivo (dic-2026):
      - q sin comillas = OR relajado que trae chat reciente de score ~0; con
        frases entrecomilladas ("RSI" "backtest") busca relevancia real.
      - sort_type=score + score=>50 (urlencode del '>') filtra solo posts top;
        mal urlencodeado ('&score=>50' crudo) pullpush devuelve 0 resultados.
      - selftext completo va en 'body' para poder extraer la spec despues."""
    st = load_reddit_state()
    if time.time() < st['cooldown_until']:
        mins = int((st['cooldown_until'] - time.time()) // 60) + 1
        print(f"  reddit: en cooldown por 429 previo, skip ({mins}m restantes)")
        return

    sub = REDDIT_SUBS[st['sub_i'] % len(REDDIT_SUBS)]
    term = REDDIT_TERMS[st['term_i'] % len(REDDIT_TERMS)]
    st['sub_i'] += 1
    if st['sub_i'] % len(REDDIT_SUBS) == 0:      # termino rota cuando rotan todos los subs
        st['term_i'] += 1

    base = "https://api.pullpush.io/reddit/search/submission/"

    def ingest(data, min_score):
        n = 0
        for p in data:
            if (p.get('score') or 0) < min_score:   # piso de traccion por tipo de consulta
                continue
            if add(q, seen, "https://www.reddit.com" + str(p.get('permalink', '')),
                   p.get('title'), (p.get('selftext') or '')[:400], 'reddit',
                   pop=p.get('score'), body=(p.get('selftext') or '')):
                n += 1
        return n

    def fetch(url):
        """regresa data o None; lanza RuntimeError('rate_limited', retry_after) en 429.
        sort_type=score es una consulta pesada en pullpush: el primer intento
        suele expirar a los 10s y el segundo entra (verificado en vivo).
        Ojo: pullpush responde 404 al re-consultar exactamente la misma query
        dentro de la ventana del limiter (no es "sin resultados") -> por eso la
        rotacion round-robin cambia (sub, termino) cada ronda."""
        for attempt, tmo in enumerate((15, 45)):
            try:
                return json.loads(get(url, timeout=tmo)).get('data', [])
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    hdr = e.headers.get('Retry-After')
                    raise RuntimeError(f'rate_limited|{hdr or ""}')
                time.sleep(3 * (attempt + 1))      # backoff corto en timeout/5xx
            except Exception:
                time.sleep(3 * (attempt + 1))
        return None

    try:
        params = urllib.parse.urlencode({'subreddit': sub, 'q': term,
                                         'size': 15, 'sort_type': 'score',
                                         'score': '>50'})
        d = fetch(base + "?" + params)
        if d is not None:
            n = ingest(d, min_score=50)
            print(f"  reddit ok: r/{sub} '{term[:36]}' -> {n} nuevos")
    except RuntimeError as e:
        # ventana del limiter de pullpush ~1h; si manda Retry-After se respeta,
        # con piso de 20m y techo de 4h para no congelar el hunter indefinidamente
        hdr = str(e).split('|')[1] if '|' in str(e) else ''
        wait = int(hdr) if hdr.isdigit() else 3600
        st['cooldown_until'] = int(time.time()) + max(1200, min(wait, 4 * 3600))
        print(f"  reddit 429: cooldown {st['cooldown_until'] - time.time():.0f}s; "
              f"la proxima ronda usa r/{REDDIT_SUBS[st['sub_i'] % len(REDDIT_SUBS)]}")
    save_reddit_state(st)


def src_x(q, seen):
    """X/Twitter via x-tweet-fetcher vendorizado (backend Nitter con instancias
    vivas, fallback FxTwitter). Sin login ni API key."""
    try:
        from xtf import Router
        router = Router()
    except Exception as e:
        print("  x ERR import:", str(e)[:80])
        return
    dead = load_x_dead()
    for term in X_TERMS:
        if term in dead:
            continue
        try:
            tweets = router.search(term, limit=15)
            n = 0
            for t in tweets or []:
                d = t if isinstance(t, dict) else getattr(t, '__dict__', {})
                author = str(d.get('author', '')).lstrip('@')
                tid = d.get('tweet_id')
                text = (d.get('text') or '').replace("\n", " ")
                if not tid:
                    continue
                pop = max(int(d.get('likes') or 0), int(d.get('views') or 0) // 100)
                if add(q, seen, f"https://x.com/{author}/status/{tid}",
                       text[:200], text, 'x', pop=pop):
                    n += 1
            print(f"  x ok: '{term[:40]}' -> {n} nuevos")
            if not tweets:
                dead.add(term)
                save_x_dead(dead)
        except Exception as e:
            print("  x ERR", term[:40], str(e)[:60])
        time.sleep(2.0)


def src_arxiv(q, seen):
    # FIX ruido 2026-12-04: el query "all:" traia papers de fisica (quark/gluon, quantum particles)
    # porque RULE_WORDS matchea 'moving average'/'momentum' en abstracts ajenos. Filtro duro:
    # exigir palabra financiera en titulo O abstract antes de encolar.
    FIN_WORDS = re.compile(r"\b(stock|stocks|equit|etf|market|trading|portfolio|return|price|"
                           r"finance|financial|invest|s&p|index)\b", re.I)
    terms = ("technical analysis profitable stock market", "moving average rule profitability equities",
             "momentum strategy exchange traded funds returns", "mean reversion equity index test")
    for t in terms:
        url = ("http://export.arxiv.org/api/query?search_query=all:" + urllib.parse.quote(t) +
               "&start=0&max_results=25")
        try:
            x = get(url)
            for m in re.finditer(r"<entry>(.*?)</entry>", x, re.S):
                e = m.group(1)
                ti = re.search(r"<title>(.*?)</title>", e, re.S)
                su = re.search(r"<summary>(.*?)</summary>", e, re.S)
                idu = re.search(r"<id>(.*?)</id>", e)
                if idu:
                    title = (ti.group(1) if ti else '').replace("\n", " ")
                    summ = (su.group(1) if su else '').replace("\n", " ")[:400]
                    if not FIN_WORDS.search(title + " " + summ):
                        continue   # paper no-financiero: descartar sin encolar
                    add(q, seen, idu.group(1).strip(), title, summ, 'arxiv')
        except Exception as e:
            print("  arxiv ERR", t, str(e)[:60])
        time.sleep(3.5)


def src_quantconnect(q, seen):
    try:
        x = get("https://www.quantconnect.com/forum/discussions/1")
        for m in re.finditer(r'href="(/forum/post/\d+[^"]*)"[^>]*>([^<]{10,200})<', x):
            add(q, seen, "https://www.quantconnect.com" + m.group(1), m.group(2), '', 'quantconnect')
    except Exception as e:
        print("  qc ERR", str(e)[:80])


def src_qs_rss(q, seen):
    # quantifiedstrategies bloquea sitemaps/RSS con challenge JS; se omite por ahora.
    return


def src_ddg(q, seen):
    import random
    engines = ("https://lite.duckduckgo.com/lite/?q=", "https://html.duckduckgo.com/html/?q=")
    qs = random.sample(QUERIES, 4)
    for qi, query in enumerate(qs):
        eng = engines[qi % 2]
        try:
            x = get(eng + urllib.parse.quote(query), timeout=15)
            links = re.findall(r'href="(https?://[^"]+)"', x)
            text = re.sub(r'<[^>]+>', ' ', x)
            for u in links[:15]:
                if any(d in u for d in ("duckduckgo.com", "google.", "yahoo.")):
                    continue
                add(q, seen, u, query, text[max(0, text.find(u.split('/')[2]) - 300):][:400], 'ddg')
        except Exception as e:
            print("  ddg ERR", query[:40], str(e)[:60])
        time.sleep(1.5)


def run_all(q, seen):
    """Reinyecta specs extraídos por agentes (cache/web_findings_*.json) en la cola como items con 'spec'.
    Nota: add() puede rechazar por score bajo; aquí se fuerza el alta porque el spec ya es accionable.
    Idempotente: si la URL base ya está en cola pero sin spec, se le añade el spec al item existente."""
    import glob, json as _json, time as _t
    for path in sorted(glob.glob(os.path.join(CACHE, "web_findings_*.json"))):
        try:
            findings = _json.load(open(path))
        except Exception:
            continue
        if not isinstance(findings, list):
            continue
        changed = False
        for f in findings:
            if not isinstance(f, dict) or not f.get('spec'):
                continue
            url = (f.get('url') or '').strip()
            if not url:
                continue
            key = re.sub(r'https?://', '', url).split('?')[0][:180]
            raw_pop = f.get('popularity')
            pop = raw_pop if isinstance(raw_pop, (int, float)) else 20
            if key in q:
                item = q[key]
                if 'spec' not in item and f.get('spec_confidence') != 'approx':
                    item['spec'] = f['spec']
                    item['status'] = 'queued_spec'
                    changed = True
                continue
            # la misma URL puede estar en cola con otra clave (p.ej. con /amp o query): buscar por url exacta
            hit = next((k for k, v in q.items() if v.get('url') == url), None)
            if hit:
                item = q[hit]
                if 'spec' not in item and f.get('spec_confidence') != 'approx':
                    item['spec'] = f['spec']
                    item['status'] = 'queued_spec'
                    changed = True
                continue
            q[key] = dict(url=url, title=(f.get('title') or '')[:200],
                          snippet=(f.get('notes') or f.get('claimed_stats') or '')[:400],
                          source='web-agent', pop=pop, score=float(pop),
                          status='queued_spec', ts=int(_t.time()), spec=f['spec'])
            seen.add(url)
            changed = True
        if changed:
            save_queue(q)

def src_youtube(q, seen):
    """Búsqueda YouTube vía innertube (API pública WEB): títulos+vistas de vídeos de estrategias."""
    import json as _J
    for term in YT_TERMS:
        try:
            body = {"context": {"client": {"clientName": "WEB", "clientVersion": "2.20240101.00.00"}}, "query": term}
            req = urllib.request.Request(
                "https://www.youtube.com/youtubei/v1/search?key=AIzaSyAO_FJ2SlqU8Q4STEHLGCilw_Y9_11qcW8",
                data=_J.dumps(body).encode(),
                headers={**UA, "Content-Type": "application/json"})
            d = _J.loads(urllib.request.urlopen(req, timeout=20).read())
            out = []
            def walk(o):
                if isinstance(o, dict):
                    if 'videoRenderer' in o:
                        v = o['videoRenderer']
                        ti = ''.join(r.get('text','') for r in v.get('title', {}).get('runs', []))
                        views = v.get('viewCountText', {}).get('simpleText', '')
                        owner = ''
                        try: owner = v['ownerText']['runs'][0]['text']
                        except Exception: pass
                        out.append((views, ti, owner, v.get('videoId')))
                    for x in o.values(): walk(x)
                elif isinstance(o, list):
                    for x in o: walk(x)
            walk(d)
            num = lambda s: int(s.replace(',', '').replace(' views', '')) if s and 'view' in s else 0
            for views, ti, owner, vid in out[:12]:
                try:
                    n = int(str(views).replace(',', '').split()[0])
                except Exception:
                    n = 0
                if n < 500 or not RULE_WORDS.search(ti): continue
                try:
                    add(q, seen, f"https://www.youtube.com/watch?v={vid}", f"{ti} [{owner}]", ti, 'youtube', pop=min(n/400.0, 60))
                except Exception as e:
                    print("  yt ADD ERR", str(e)[:60])
        except Exception as e:
            print("  yt ERR", term[:35], str(e)[:60])
        time.sleep(1.2)


YT_TERMS = [
    "SPY trading strategy backtested win rate",
    "best ETF rotation strategy backtest results",
    "mean reversion SPY strategy rules backtest",
    "golden cross strategy tested 30 years",
    "RSI 2 Connors strategy backtest",
    "buy the dip strategy backtest S&P 500",
]


def run_round():
    seen = load_seen()
    q = load_queue()
    before = len(q)
    for fn in (src_hn, src_youtube, src_qs_rss, src_quantconnect, src_reddit, src_x, src_arxiv, src_ddg):
        try:
            fn(q, seen)
        except Exception as e:
            print(f"{fn.__name__} fatal:", str(e)[:100])
    run_all(q, seen)
    save_seen(seen)
    save_queue(q)
    print(f"round done: queue {before} -> {len(q)}")


if __name__ == '__main__':
    rounds = 1
    if '--rounds' in sys.argv:
        rounds = int(sys.argv[sys.argv.index('--rounds') + 1])
    for i in range(rounds):
        print(f"=== discovery round {i+1}/{rounds} ===")
        run_round()
        if i < rounds - 1:
            time.sleep(60)
