import pulse, json, time, shutil, os, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.parse import urlsplit
pulse.HOME=Path(tempfile.mkdtemp())
dest=Path('public')
dest.mkdir(exist_ok=True)
shutil.copyfile('index.html',dest/'index.html')
with ThreadPoolExecutor(3) as pool:
    list(pool.map(pulse.update,[pulse.BOARD,'家庭教育','运动','留学教育','高校动态']))
data=pulse.read()['data']
rows={}
for group,d in data.items():
    print(group,len(d['rows']),d['ok'],d['bad'])
    for r in d['rows']:
        if urlsplit(r['u']).scheme in ('http','https'):rows[(r['p'],r['u'])]=r
old={}
repo=os.getenv('GITHUB_REPOSITORY','')
if repo:
    try:
        owner,name=repo.split('/')
        with urlopen(f'https://{owner}.github.io/{name}/feed.json',timeout=10) as f:
            old=json.load(f)
    except Exception:pass
at=max(x['at'] for x in data.values()) if rows else old.get('at',0)
for r in old.get('rows',[]):
    if 0<=time.time()-r['d']<604800:rows.setdefault((r['p'],r['u']),r)
bad=sorted({k for d in data.values() for k in d['bad'] if not any(k in other['ok'] for other in data.values())})
feed=dict(at=at,bad=bad,rows=sorted(rows.values(),key=lambda r:-r['d'])[:6500])
(dest/'feed.json').write_text(json.dumps(feed,ensure_ascii=False))
print('Articles',len(rows))
