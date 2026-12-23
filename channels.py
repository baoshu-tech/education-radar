import datetime as dt, time, html, re, json, os
from urllib.parse import urljoin,urlsplit
from concurrent.futures import ThreadPoolExecutor
import pulse
WX='微信公众号'
RED='小红书'
profiles=['MzA5NTE2NTIwMQ','Mzg4ODY1NTUwOQ','MjM5NDU0Mjk2MQ','MzI1MjcwNzExMg','MjM5NTcxNTQ3MA','MzA3MDE5NjAwNw','MjM5MjMzMTg0MQ','MjM5MTIyNzY0Mg','MjM5NTE1MzcwMQ','MzA3OTc4Mzg1Nw','MjM5MDM1ODUzMg','MzA5MzAwMTUxNg','MjM5MjAzMTA2MA','MzkxOTE4Njg0Ng','MzkwNjAyMzkxOQ','MjM5ODA4OTIyMA','MjM5ODIwMTM4Mg','MzAxMDAwMzU1Nw','MzIzNjU1MzUyOA','MzU5OTQwMDc5Nw','MzA5NzIwMjQzMA','MjM5MjczMDI0Ng','MjM5NzQzOTgyMA']
def clean(s):return re.sub(r'\s+',' ',pulse.clean(s)).strip()
def dates(s):
    now=dt.datetime.now(pulse.CN)
    for z in re.findall(r'(?:20\d\d-)?\d\d-\d\d(?:[ T]\d\d:\d\d(?::\d\d)?)?',s):
        try:
            t=dt.datetime.fromisoformat((str(now.year)+'-' if z[2]=='-' else '')+z).replace(tzinfo=pulse.CN)
            if t>now and z[2]=='-':t=t.replace(year=now.year-1)
            yield int(t.timestamp()),len(z)<=10
        except ValueError:pass
def profile(read,key):
    addr='https://freewechat.com/profile/'+key+'=='
    try:
        page=read(addr).decode('utf8','replace')
        heading=re.search(r'<h1\b[^>]*>(.*?)</h1>',page,re.S)
        if not heading:print('Profile empty',key,len(page));return []
        account=clean(heading[1])
        if not account or len(account)>50:return []
        out=[];end=0
        for a in re.finditer(r'<a\b[^>]*href=["\']((?:https://freewechat.com)?/a/[^"\']+)["\'][^>]*>(.*?)</a>',page,re.S):
            t=clean(a[2]);u=urljoin(addr,html.unescape(a[1]))
            if len(t)<3 or '阅读存档' in t:continue
            pre=page[max(end,a.start()-1800):a.start()]
            end=a.end()
            stamps=list(dates(pre))
            if not stamps:continue
            ts,day=stamps[-1]
            if not 0<=time.time()-ts<604800:continue
            if '已被发布者删除' in pre or '此内容因违规' in pre:continue
            out.append(dict(t=t[:240],u=u,s=account,p=WX,d=ts,day=day,f='图文',n=1,via='公开存档'))
        print('Profile',account,len(out),len(page))
        if key=='MjM5NDU0Mjk2MQ':
            i=page.find('href="/a/')
            print('Article format',re.sub(r'\s+',' ',page[max(i-280,0):i+215]))
        return out
    except Exception as ex:print('Profile error',key,type(ex).__name__);return []
def hourly(read,i):
    when=dt.datetime.now(pulse.CN)-dt.timedelta(hours=i)
    url='https://raw.githubusercontent.com/solarhell/hot-search-crawler/HEAD/data/'+when.strftime('%Y-%m-%d/%H')+'.json'
    out=[]
    try:
        doc=json.loads(read(url))
        for b in doc['boards']:
            if not b['ok'] or b.get('platform') not in ('rednote','xhs','xiaohongshu') and b.get('name')!=RED:continue
            ts=pulse.stamp(b['fetched_at'])
            for x in b['items']:
                if not x['url'].startswith('https://') or not ('.'+(urlsplit(x['url']).hostname or '')).endswith('.xiaohongshu.com'):continue
                out.append(dict(p=RED,s='小红书热榜',d=ts,u=x['url'],t=x['title'],f='话题',rank=int(x['rank']),heat=int(x.get('hot') or 0),n=1,archive=True))
    except Exception:pass
    return out
def fetch(read):
    with ThreadPoolExecutor(4) as ex:
        wx=[r for part in ex.map(lambda k:profile(read,k),profiles) for r in part]
        red=[r for part in ex.map(lambda i:hourly(read,i),range(0,7)) for r in part]
    print('WX archive',len(wx),'Red hourly',len(red))
    return wx+sorted(red,key=lambda r:-r['d'])
def key(r):return r['s']+'|'+r['t'] if r['p']==WX else r['t']
def stats(rows,old):
    result={}
    for p in [WX,RED]:
        prev=old.get('health',{}).get(p,{})
        seen={key(r) for r in old.get('rows',[]) if r['p']==p}
        batch=[r for r in rows if r['p']==p and (p==WX or r.get('rank'))]
        now=int(time.time())
        latest=max([r['d'] for r in batch],default=0)
        ok=bool(batch) and (p==WX or now-latest<14400)
        result[p]=dict(ok=ok,last=now if ok else prev.get('last',0),latest=latest or prev.get('latest',0),count=len(batch),fresh=len({key(r) for r in batch}-seen) if old else None)
    print('Channel checks',result)
    return result
