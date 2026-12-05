"""Archive exact public source bytes and bibliographic metadata separately from market data."""
import argparse
from datetime import date, datetime, timezone
from pathlib import Path
import urllib.request
from urllib.parse import urlsplit
from lab.market import digest
from lab.research import save

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('url')
    p.add_argument('--published',required=True,type=date.fromisoformat)
    p.add_argument('--out',type=Path,default=Path('research-state/sources'))
    args=p.parse_args()
    if urlsplit(args.url).scheme!='https':
        p.error('Se requiere URL HTTPS')
    with urllib.request.urlopen(args.url,timeout=30) as response:
        raw=response.read(8_000_001)
        if len(raw)>8_000_000:
            raise ValueError('Fuente mayor a 8 MB')
        final_url=response.geturl()
    folder=args.out/digest(raw)
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'document').write_bytes(raw)
    receipt=dict(url=args.url,resolved=final_url,sha256=folder.name,published=str(args.published),
                 captured=datetime.now(timezone.utc).isoformat())
    save(folder/'source.json',receipt)
    print(folder)
