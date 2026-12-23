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
        return out
    except Exception as ex:print('Profile error',key,type(ex).__name__,getattr(ex,'code',''));return []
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
        wx=syndicate(read)
        first=profile(read,profiles[0])
        wx.extend(first)
        wx.extend(profile(read,profiles[1]))
        if first or profile(read,profiles[2]):wx.extend(r for part in ex.map(lambda k:profile(read,k),profiles[2:]) for r in part)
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

FEEDS={
 '经济学人双语精读':'3db1babbdeeb84327cf6b5315e98d5f40925ae13',
 '广州图书馆':'b71eecec99bc3b09f1fcf1ff623e5f21f71aa0cf',
 '莫言读书会':'6324f2c5d7c2413541a11589b64d7fcb63417ff7',
 'PaperWeekly':'3be891c2f4e526629ab055a297cc2cd6c1f0a563',
 '集智俱乐部':'8540570d27c0bfe0a219173cf1ace83ae79445cb',
 'Datawhale':'4d620d988cb21cfeefd2263207221f0dc70df9ff',
 '新智元':'ede30346413ea70dbef5d485ea5cbb95cca446e7',
 '量子位':'7131b577c61365cb47e81000738c10d872685908'}
def wxitem(title,url,name,date,desc):
    if not title or not name or not url or not date:return
    parts=urlsplit(url.strip())
    if parts.hostname!='mp.weixin.qq.com' or not re.match('^/s(/|$)',parts.path):return
    if not 0<=time.time()-date<604800:return
    title=clean(title)[:200]
    txt=clean(desc or '')
    if title in txt:txt=txt.replace(title,'',1).strip()
    if name in ('量子位','新智元','PaperWeekly','集智俱乐部','Datawhale') and not re.search(r'香港|港大|港校|港中文|留学|出国|学生|家长|英语|教育|校园|师生|博士|考研|高考|学习方法|招生|升学|大学|高校|学院|硕士|科研|学术|名校|本科|实习|教师|老师|就业|毕业',title+txt[:220]):return
    return dict(t=title,s=name,p=WX,u='https://mp.weixin.qq.com'+parts.path+('?'+parts.query if parts.query else ''),d=date,f='图文',n=1,summary=txt[:68] if not txt.startswith('http') else '',via='公众号原文')
def rss(read,name):
    import xml.etree.ElementTree as ET
    out=[]
    try:
        root=ET.fromstring(read('https://wechat2rss.xlab.app/feed/'+FEEDS[name]+'.xml'))
        nodes=root.findall('.//item')+root.findall('.//{*}entry')
        for it in nodes[:50]:
            link=it.find('{*}link')
            if link is None:continue
            url=link.get('href') or link.text
            raw=it.findtext('{*}pubDate') or it.findtext('{*}published') or it.findtext('{*}updated')
            if not raw:continue
            r=wxitem(it.findtext('{*}title'),url,name,pulse.stamp(raw),it.findtext('{*}description') or it.findtext('{*}summary') or it.findtext('{*}encoded'))
            if r:out.append(r)
        print('RSS',name,len(nodes),len(out),[urlsplit((i.findtext('{*}link') or '')).hostname for i in nodes[:1]])
    except Exception as ex:print('RSS',name,type(ex).__name__,getattr(ex,'code',''))
    return out
def syndicate(read):
    with ThreadPoolExecutor(3) as ex:
        out=[r for batch in ex.map(lambda name:rss(read,name),FEEDS) for r in batch]
    try:
        doc=json.loads(read('https://raw.githubusercontent.com/zhuangjunhong21-blip/wechat-rss-feeds/main/feed-articles.json'))
        print('Syndicated',doc.get('generatedAt'))
        for account in doc.get('accounts',[]):
            for item in account.get('articles',[]):
                t=item.get('title','')
                if not re.search('香港|中小学|高校|港大|港校|港八|留学|英语|家长|高中|升学|学生|校园|大学|教育|高考|雅思|托福|学费|博士|硕士',t):continue
                r=wxitem(t,item['link'],account['name'],pulse.stamp(item['pubDate']),item.get('contentText'))
                if r:out.append(r)
    except Exception as ex:print('Syndicated',type(ex).__name__)
    return out
