"""Catalog of published rules, queue, historical results, and mining families."""
import argparse
import json
from catalog import CATALOG
from bb_extra2 import BB_CATALOG
from mine_specs import setups_long, setups_short
from lab.market import ROOT, UNIVERSE

US = ['SPY','QQQ','DIA','IWM']
PILOTS = {
    'gc10x200_spy_deathcross': ('tendencia',['SPY'],dict(kind='cross',fast=10,slow=200,confirm=1)),
    'dual_momentum_126': ('rotación',US,dict(kind='momentum',lookback=126,skip=21,every=21,top=1)),
    'dual_momentum_126_ampliado': ('rotación',list(UNIVERSE),dict(kind='momentum',lookback=126,skip=21,every=21,top=1)),
    # Williams %R auténtico (bb_extra2.willr_n) sobre QQQ; la ficha publicada era un proxy lowest_close.
    'willr5_90_exit_sma5': ('reversión',['QQQ'],dict(kind='willr',bb_kind='willr',willr_n=5,buy_above=90,exit_sma=5,trend=False)),
}


def inventory():
    result = {}
    def add(name, family, spec, source, status='pendiente de reproducción'):
        result[name] = dict(id=name,family=family,spec=spec,source=source,status=status,
                            universe=spec.get('universe',US),data='OHLC diario ajustado, eventos y DFF',
                            signal=spec.get('signal','cierre'),execution=spec.get('entry','next_open'),
                            exit=spec.get('exit','ver regla en fuente'),commission_bps=5,
                            benchmark='ETF o canasta pasiva del mismo universo')
    def family(spec):
        return 'tendencia' if spec.get('setup',{}).get('kind')=='golden_cross' else 'reversión'
    for name,spec in CATALOG.items():
        add(name,family(spec),spec,'catalog.py')
    for name,spec in BB_CATALOG.items():
        if name not in result:
            add(name,'reversión',spec,'bb_extra2.py')
    queue = json.loads((ROOT/'cache/queue.json').read_text())
    for key,item in queue.items():
        if item.get('spec'):
            spec = item['spec']
            add('web:'+key[:60],family(spec),spec,item.get('url'),
                'pendiente de especificación' if spec.get('entry')=='same_close' else 'pendiente de reproducción')
    for key,row in json.loads((ROOT/'cache/results.json').read_text()).items():
        if key not in result:
            add(key,'pendiente',row.get('spec') or {},row.get('url','cache/results.json'),'pendiente de especificación')
    for side,setups in [('long',setups_long()),('short',setups_short())]:
        for fam,setup,tag in setups:
            add(f'mining/{side}/{tag}', 'shorts' if side=='short' else family({'setup':setup}),
                dict(side=side,setup=setup,exit='grilla exits(), stops(), filters()'), 'mine_specs.py')
    for name,fam in [('turnaround_tue','calendario'),('january','calendario'),('month_end','calendario'),
                     ('sell_in_may','calendario'),('overnight','calendario'),('rotation','rotación'),
                     ('vol_target','volatilidad'),('ruptura','rupturas'),('short_bear_overlay','shorts'),
                     ('multi_asset_dd_budget','cartera'),('ibsbear_reversion','reversión')]:
        source = {'vol_target':'vol_target.py','ruptura':'Sin regla de ruptura aprobada',
                  'short_bear_overlay':'DISENO_FACTORIAS.md','multi_asset_dd_budget':'DISENO_FACTORIAS.md',
                  'ibsbear_reversion':'DISENO_FACTORIAS.md'}.get(name,'multi.py')
        add(name,fam,{},source,'pendiente de especificación' if name=='ruptura' else 'pendiente de reproducción')
    for name,(fam,universe,rule) in PILOTS.items():
        add(name,fam,dict(rule,universe=universe,exit='cambio de régimen' if fam=='tendencia' else 'rebalanceo'),
            'EVALUACION_PENDIENTES.md','habilitada')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('id',nargs='?')
    args=parser.parse_args()
    entries=inventory()
    print(json.dumps(entries[args.id] if args.id else entries,indent=2,ensure_ascii=False))
