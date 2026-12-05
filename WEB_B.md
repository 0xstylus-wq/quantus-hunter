# Agent B — Web Findings Report (US ETF daily rule-based strategies)

**Findings recorded:** 35 entries in `hunting/cache/web_findings_b.json`
(21 with an executable engine spec, 14 recorded with `spec: null` because they need primitives the engine lacks — calendar setups, IBS/Donchian range indicators, two-MA crosses, shorts, intraday.)

Sources searched aggressively (crawlers blocked on reddit/SSRN/QS main site): quantifiedstrategies.substack.com (main QS mirror — richest source), reproquant.com, naaim.org (academic PDF), tactfolio.com, tradinginvestingstrategies.substack.com, elitetrader.com, alvarezquanttrading.com. ~25 distinct queries/fetches.

## Top findings ranked by traction

| # | Strategy | Universe | Spec confidence | Claimed stats | Traction evidence |
|---|----------|----------|-----------------|---------------|-------------------|
| 1 | Connors RSI(2)<10 + SMA200 filter (canonical) | SPY | approx→complete core | avg 0.9%/trade, CAGR ~9%, DD 34%; reproquant: $80.7k final from $10k, DD −30% unfiltered / −15.6% filtered | Most famous retail mean-reversion system; QS explainer + independent reproducible study (reproquant Jul 2026) |
| 2 | IBS reversal (buy <0.1/0.2, sell >0.8/0.9) | QQQ/SPY | **null — missing primitive** | QQQ: 0.9%/trade, 70% WR, ~14%/yr; SPY +40% vs benchmark, DD <3%; academic: IBS<0.2 → +0.35% next day | QS post 13 likes (site record); NAAIM peer-cited paper; entire strategy family across 3 posts |
| 3 | Turnaround Tuesday / gap-down one-day hold | SPY | complete (engine gap_down) | 212 trades, 56% WR, 0.3%/trade at only 2.5% exposure | Documented since 2012 on QS; 3 separate QS posts incl. May-2026 "best reversal strategy" with 4 likes/4 comments |
| 4 | Turn-of-Month (+MA filter) | SPY | null — calendar primitive missing | TOM+MA: 167 trades, 67% WR, PF 2.8, DD 15%; base TOM beats B&H since 1960 with half the DD at 33% exposure | Appears in 3 QS posts; Ultimo effect has 60 years of literature; 9 likes (above QS avg) |
| 5 | Three consecutive down closes, one-day hold | SPY | **complete** | 714 trades, 62% WR, 0.26%/trade, DD 17% | Headline entry in the "65 SPY Trading Strategies" mega-post (QS's most-linked article) + close-entry list post |
| 6 | Donchian / Turtle breakout trend following | SPY | approx proxy only — missing primitive | QS: PF 3.1, avg 6.8%/trade, DD 14%; Turtle folklore ($2M→$175M Dennis experiment) | Most replicated system in trading history; elitetrader + Alvarez + QS all test it |
| 7 | QQQ RSI(3)<22 + rising EMA100 + VWAP filter | QQQ | approx (core only) | 215 trades, PF 3.54 | Headline of the high-traffic "4 QQQ trading strategies" post |
| 8 | Cutler RSI(3)<10 next-open on QQQ | QQQ | approx | 454 trades, PF 2.1 | Classic from Cutler's book; same QS article |
| 9 | Golden Cross (SMA50>200) | SPY | null — needs sma_cross | 31 trades/33y; DD control, trails B&H on CAGR | "One of the most quoted signals in TA"; reproquant + QS both backtested 2026 |
| 10 | Faber 10-month SMA timing | SPY | null — monthly cadence | Cut worst S&P drawdown by >half (ETF era) | One of the most cited trend rules in academic literature (Faber 2007) |

## Best three candidates to backtest first

**1. Connors RSI(2) family on SPY (#1, #2, and the QS RSI<15 close-entry variant).** It has the deepest independent validation of anything found: QuantifiedStrategies' free rules (RSI(2)<15 at close, exit when close > yesterday's high — PF 2.6), reproquant's fully-reproducible Python study with costs (final equity $41k–$81k per $10k depending on filter), and decades of forum/YouTube traction. The engine can run the core exactly (`rsi_dip n=2 level=15, same_close` + short max_hold) and grid the SMA-200 filter on/off — reproquant showed the filter halves drawdown (−30% → −15.6%) at some CAGR cost, which is precisely the tradeoff our pipeline should quantify.

**2. Three-down-closes / consecutive-decline mean reversion (#5).** The only high-traction strategy with a *complete* engine-expressible spec: `lower_closes k=3 → same_close → max_hold 1` reproduces QS's exact rules (714 trades, 62% WR). Zero approximation risk makes it the cleanest A/B against the crawler's existing catalog, and its variants (k=2..5, hold 1–3 days) form a cheap grid over an entire documented anomaly family.

**3. Turnaround Tuesday / gap-down fade (#3 + #26).** Engine `gap_down pct` setup maps directly onto the source rule (≥1% down day → one-day hold), and the claimed edge is exposure-efficient (0.3%/trade at 2.5% time in market — risk-adjusted it competes with far more active systems). It also cross-validates against academic day-of-week literature, unlike most QS claims.

## Structural gaps found while encoding specs (recommend to Agent C / engine owner)

Three missing primitives would unlock ~10 of the 35 findings, all high-traction:
1. **IBS setup** (`(close-low)/(high-low)` band crossing) — unlocks the single most-cited indicator family found (QS record likes + academic paper). Highest-value addition.
2. **Calendar setup** (day-of-month / month-window gates) — unlocks Turn-of-Month, pre-holiday, Russell June window; TOM+MA is QS's PF-2.8 flagship.
3. **Donchian breakout setup** (N-day high/low close) + `sma_cross` filter — unlocks Turtle/Donchian and Golden Cross families.

Also note: engine lacks an "exit when close > prior high" primitive, which is QS's most common exit; every RSI strategy above approximates it with short max_hold, so grid results should be read as lower bounds on those systems' quality.

## Caveats
- QS individual posts paywall the exact "Trading Rules" block; entries marked `approx` use either rules stated in free body text or canonical published variants of the named system. Claimed stats are quoted verbatim from sources (one PF=36 claim is likely a typo for 3.6 and flagged).
- Short-leg, options, leveraged-ETF-timing, and intraday strategies were recorded with `spec: null` per pipeline rules (engine docstring also marks shorts unsupported for the relevant setups).
