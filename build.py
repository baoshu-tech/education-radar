import pulse, json, time, shutil, os, tempfile, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen, Request
from urllib.parse import urlsplit, quote, urlencode
from xml.etree import ElementTree as ET
pulse.HOME=Path(tempfile.mkdtemp())
dest=Path('public')
dest.mkdir(exist_ok=True)
shutil.copyfile('index.html',dest/'index.html')
pulse.QUERIES+=['香港教育 OR 香港大学 OR 港校 OR 港大 OR 香港升学 OR 香港插班 OR 香港高考 OR 香港留学 OR 香港中小学 OR DSE']
sources={
 '抖音':('douyin','douyin.com'), '小红书':('rednote','xiaohongshu.com'),
 '微博':('weibo','weibo.com'), '百度':('baidu','baidu.com'),
 '哔哩哔哩':('bili','bilibili.com'), '今日头条':('toutiao','toutiao.com')}
def read(url):
    with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; EducationRadar/2.0)'}),timeout=10) as f:
        return f.read(5000000)
def archive():
    result={}
    for url in ['https://solarhell.github.io/hot-search-crawler/latest.json','https://raw.githubusercontent.com/solarhell/hot-search-crawler/HEAD/data/latest-hourly.json']:
        try:
            doc=json.loads(read(url))
            for b in doc['boards']:
                name={'douyin':'抖音','weibo':'微博','xiaohongshu':'小红书','rednote':'小红书','xhs':'小红书'}.get(b['platform'])
                if not name or not b.get('ok') or result.get(name):continue
                ts=pulse.stamp(b.get('fetched_at') or doc['generated_at'])
                if not 0<=time.time()-ts<86400:continue
                rows=[]
                for item in b['items']:
                    t=item['title'].strip()
                    u=item.get('url','')
                    domain=sources[name][1]
                    if not u.startswith('https://') or not ('.'+(urlsplit(u).hostname or '')).endswith('.'+domain):continue
                    rows.append(dict(t=t,p=name,s=name+'热榜',u=u,n=1,d=ts,f='话题',rank=int(item['rank']),heat=int(item.get('hot') or 0),summary='',archive=True))
                result[name]=rows
            print('Archive',doc.get('generated_at'),{k:len(v) for k,v in result.items()})
            if len(result)==3:break
        except Exception as e:print('Archive',type(e).__name__)
    return result
def baidu():
    data=json.loads(read('https://top.baidu.com/api/board?tab=realtime'))['data']['cards'][0]['content']
    rows=[]
    for item in data:
        t=item.get('word')
        if not t or item.get('isTop'):continue
        rows.append(dict(t=t,p='百度',s='百度热搜',u='https://www.baidu.com/s?wd='+quote(t),n=1,d=int(time.time()),f='话题',rank=len(rows)+1,heat=int(item.get('hotScore') or 0),summary=pulse.clean(item.get('desc'))[:180]))
    return rows

def hot(name):
    if archived.get(name):return archived[name]
    if name=='百度':
        try:return baidu()
        except Exception as e:print('baidu',type(e).__name__)

    slug,host=sources[name]
    urls=[]
    if name=='抖音':
        urls+=['https://aweme.snssdk.com/aweme/v1/hot/search/list/','https://www.iesdouyin.com/web/api/v2/hotsearch/billboard/','https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383']
    if name=='今日头条':urls.append('https://www.toutiao.com/hot-event/hot-board/?origin=toutiao_pc')
    for url in urls:
        try:
            doc=json.loads(read(url))
            items=doc.get('data',doc.get('word_list',[]))
            if isinstance(items,dict):items=items.get('word_list',items.get('list',[]))
            out=[]
            for i,item in enumerate(items[:100],1):
                t=item.get('title') or item.get('word') or item.get('Title')
                if not isinstance(t,str) or not t.strip():continue
                u=item.get('link') or item.get('url') or item.get('Url') or ''
                if u.startswith('//'):u='https:'+u
                h=urlsplit(u).hostname or ''
                if not (h==host or h.endswith('.'+host)) or not u.startswith('https://'):
                    if name=='抖音':u='https://www.douyin.com/search/'+quote(t)
                    elif name=='百度':u='https://www.baidu.com/s?wd='+quote(t)
                    elif name=='小红书':u='https://www.xiaohongshu.com/search_result?keyword='+quote(t)
                    else:continue
                v=item.get('HotValue') or item.get('hot_value') or item.get('score') or item.get('hot') or 0
                out.append(dict(t=t.strip(),p=name,s=name+'热榜',u=u,n=1,d=int(time.time()),f='话题',rank=i,summary=pulse.clean(item.get('desc') or item.get('description') or '')[:200],heat=int(v) if str(v).isdigit() else 0))
            if out:
                print(name,urlsplit(url).hostname,len(out))
                return out
        except Exception as e:print(name,urlsplit(url).hostname,type(e).__name__)
    return []
def indexed(pair):
    name,host=pair
    query='site:'+host+' (留学 OR 英语 OR 大学生 OR 教育 OR 香港升学 OR 高考 OR 家长 OR 校园) when:7d'
    url='https://news.google.com/rss/search?'+urlencode(dict(q=query,hl='zh-CN',gl='CN',ceid='CN:zh-Hans'))
    out=[]
    try:
        root=ET.fromstring(read(url))
        for it in root.findall('.//item'):
            src=it.find('source')
            h=urlsplit(src.get('url','')).hostname if src is not None else ''
            if h and (h==host or h.endswith('.'+host)):
                blob=b'<rss><channel>'+ET.tostring(it,encoding='utf-8')+b'</channel></rss>'
                for r in pulse.parse(blob,'Google 新闻'):
                    r['p']=name
                    out.append(r)
    except Exception as e:print(name,type(e).__name__)
    return out
def extras():
    import html,gzip
    def get(url):
        raw=read(url)
        if raw.startswith(b'\x1f\x8b'):raw=gzip.decompress(raw)
        return json.loads(raw)
    def clean(s):
        return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]*>', ' ',s or ''))).strip()[:220]
    for site in ['ell','english']:
        try:
            items=get('https://api.stackexchange.com/2.3/questions?'+urlencode(dict(site=site,sort='votes',order='desc',pagesize=60,filter='withbody',fromdate=int(time.time())-604800)))['items']
            for x in items:
                if type(x.get('view_count'))!=int:continue
                yield dict(t=clean(x['title']),s='英语问答 · '+site.upper(),p='Stack Exchange',f='图文',u=x['link'],d=x['creation_date'],n=1,views=x['view_count'],summary=clean(x.get('body')))
        except Exception as e:print(site,type(e).__name__)
    try:
        for x in get('https://api.bilibili.com/x/article/rank/list?cid=0&day=3&platform=web')['data']['list']:
            v=x.get('stats',{}).get('view')
            if type(v)!=int:continue
            yield dict(t=clean(x['title']),s='哔哩哔哩专栏',p='哔哩哔哩',f='图文',u='https://www.bilibili.com/read/cv'+str(int(x['id'])),d=int(x['publish_time']),n=1,views=v,summary=clean(x.get('summary')))
    except Exception as e: print('bili articles',type(e).__name__)
    try:
        for x in get('https://api.bilibili.com/x/web-interface/popular?ps=50&pn=1')['data']['list']:
            yield dict(t=clean(x['title']),s=clean(x['owner']['name']),p='哔哩哔哩',f='视频',u='https://www.bilibili.com/video/'+x['bvid'],d=x['pubdate'],n=1,plays=x['stat']['view'],summary=clean(x.get('desc')))
    except Exception as e: print('bili videos',type(e).__name__)

def describe(rows):
    from collections import defaultdict,Counter
    groups=defaultdict(list)
    def grams(t):
        s=re.sub(r'[\W_]+','',t.lower())
        return {s[i:i+3] for i in range(len(s)-2)}
    for i,r in enumerate(rows):
        for g in grams(r['t']):groups[g].append(i)
    for i,r in enumerate(rows):
        if r.get('summary') and not r.get('related'):continue
        gs=grams(r['t'])
        counts=Counter(j for g in gs if len(groups[g])<45 for j in groups[g] if j!=i)
        refs=set()
        for j,n in counts.most_common(15):
            if n<4:break
            v=rows[j]
            if v['s']==r['s'] or abs(v['d']-r['d'])>172800:continue
            other=grams(v['t'])
            if n<0.58*min(len(gs),len(other)) or n<0.27*max(len(gs),len(other)):continue
            refs.add(v['s'])
            if v.get('summary') and not v.get('related') and len(v['summary'])>=18 and n>=0.88*max(len(gs),len(other)) and not re.search('相关报道|^https?',v['summary']):
                r['summary']=v['s']+' · '+v['summary'][:140]
                r['related']=True

            if not r.get('summary') and len(other-gs)>3 and len(v['t'])>=12:
                r['summary']='相关报道 · '+v['s']+'「'+v['t'][:85]+'」'
                r['related']=True
        if refs:r['mentions']=len(refs)+1
    changed=0
    for r in rows:
        if r.get('summary') or not r.get('rank'):continue
        gs=grams(r['t'])
        for j,n in Counter(j for g in gs for j in groups[g]).most_common(12):
            v=rows[j]
            if v['s']==r['s'] or abs(v['d']-r['d'])>86400 or len(v['t'])<len(r['t'])+5:continue
            if n<max(4,len(gs)*0.68):continue
            r['summary']='相关报道 · '+v['s']+'「'+v['t'][:85]+'」'
            r['related']=True
            changed+=1
            break
    print('Chart context',changed)

WX='微信公众号'
focus=('留学杂志','谷雨星球')
HK_CN=[
 '香港','香港教育 OR 香港升学 OR 香港高考 OR 港校 OR 香港留学 OR 赴港读书',
 '香港小学 OR 香港中学 OR 香港中小学 OR 香港插班 OR 港宝 OR 港籍生 OR 跨境生 OR 中一派位 OR 小一入学',
 'DSE OR HKDSE OR 港八 OR 港八大 OR 港三 OR 港五 OR 香港国际学校 OR 香港直资 OR 香港幼稚园',
 '香港大学 OR 香港中文大学 OR 香港科技大学 OR 港大 OR 港中文 OR 港科大',
 '香港城市大学 OR 香港理工大学 OR 香港浸会大学 OR 岭南大学 OR 香港教育大学 OR 港城大 OR 港理工 OR 港浸会 OR 港教大',
 '香港身份 OR 香港人才 OR 高才通 OR 优才计划 OR 受养人 OR 香港租房 OR 赴港 OR 留港']
HK_TW=['香港','香港教育 OR 教育局 OR 港校 OR 港大 OR 中大 OR 科大 OR 城大 OR 浸大 OR 教大 OR 理大 OR 嶺大',
 '升中 OR 升小 OR 派位 OR 文憑試 OR DSE OR 直資 OR 插班 OR 幼稚園 OR 小一 OR 中一 OR 叩門 OR 學額 OR 校網',
 '香港大學 OR 香港中文大學 OR 香港科技大學 OR 香港理工大學 OR 香港城市大學 OR 香港教育大學 OR 香港浸會大學 OR 嶺南大學']
WECHAT=['香港','香港教育','香港升学 OR 香港中小学 OR 香港插班 OR 香港学校 OR 港宝 OR 香港身份',
 '香港大学 OR 港大 OR 港校 OR 香港留学 OR 港八大 OR 港八 OR 港三 OR DSE',
 '港中文 OR 港科大 OR 港城大 OR 港理工 OR 港浸会 OR 港教大 OR 岭南大学',
 '留学','家庭教育 OR 亲子 OR 家长','升学 OR 高考 OR 考研','雅思 OR 英语 OR 托福','国际教育 OR 国际学校 OR 留学生',
 '"谷雨星球"','"留学杂志"','"我在香港大学读最热门专业"']
def hkfeed(job):
    phrase,locale,wx=job
    hk=locale=='HK'
    q=('site:mp.weixin.qq.com ' if wx else '')+'('+phrase+') when:7d'
    url='https://news.google.com/rss/search?'+urlencode(dict(q=q,hl='zh-HK' if hk else 'zh-CN',gl=locale,ceid='HK:zh-Hant' if hk else 'CN:zh-Hans'))
    out=[]
    try:
        xml=read(url)
        sources={}
        for it in ET.fromstring(xml).findall('.//item'):
            e=it.find('source')
            if e is not None:sources[it.findtext('link')]=urlsplit(e.get('url','')).hostname
        for r in pulse.parse(xml,'Google 新闻'):
            if sources.get(r['u'])=='mp.weixin.qq.com':
                r['p']=WX
                r['s']=r['s'] if r['s'] not in ('微信公众平台','mp.weixin.qq.com','微信') else WX
            elif wx:continue
            if any(x in phrase for x in focus) or '我在香港大学' in phrase:
                print('Account search',phrase,r['t'][:70],r['s'])
            out.append(r)
    except Exception as ex:print('HK RSS',locale,type(ex).__name__)
    return out
def sogou(term):
    import html
    url='https://weixin.sogou.com/weixin?'+urlencode(dict(type=2,query=term,ie='utf8'))
    out=[]
    try:
        doc=read(url).decode('utf8','replace')
        for block in re.findall(r'<li\b[^>]*id="sogou_vr_11002601_box_\d+"[^>]*>(.*?)</li>',doc,re.S):
            def part(p):
                m=re.search(p,block,re.S)
                return pulse.clean(m.group(1)) if m else ''
            title=part(r'<h3.*?>(.*?)</h3>')
            author=part(r'<span[^>]*class="all-time-y2"[^>]*>(.*?)</span>') or part(r'<a[^>]+class="account"[^>]*>(.*?)</a>')
            ts=part(r"timeConvert\(['\"]?(\d{10})")
            href=part(r'<h3.*?<a[^>]*href="([^"]+)"')
            if href.startswith('/link?'):href='https://weixin.sogou.com'+href
            if not (title and author and ts and urlsplit(href).hostname in ['weixin.sogou.com','mp.weixin.qq.com']):continue
            if not 0<=time.time()-int(ts)<604800:continue
            out.append(dict(s=author,p=WX,n=1,d=int(ts),t=title,u=href,summary=part(r'<p class="txt-info".*?>(.*?)</p>')[:170],f='图文'))
        print('Weixin index',term,len(out),len(doc))
    except Exception as ex:print('Weixin index',term,type(ex).__name__)
    return out
def dedicated():
    jobs=[(x,'CN',False) for x in HK_CN]+[(x,'HK',False) for x in HK_TW]+[(x,'CN',True) for x in WECHAT]+[(x,'HK',True) for x in ('香港','港大 OR 港校 OR 香港教育 OR 升学 OR DSE')]
    with ThreadPoolExecutor(4) as workers:
        batches=list(workers.map(hkfeed,jobs))
    for k in [*focus,'香港教育','香港中小学','港八大']:
        batches.append(sogou(k))
    print('Additional WX',sum(r['p']==WX for batch in batches for r in batch))
    return batches

def build():
    global archived
    archived=archive()
    with ThreadPoolExecutor(5) as workers:
        topics=dict(zip(sources,workers.map(hot,sources)))
        domains={k:v[1] for k,v in sources.items() if k not in ('百度','微博')}
        domains['微信公众号']='mp.weixin.qq.com'
        indexed_rows=list(workers.map(indexed,domains.items()))
    with ThreadPoolExecutor(3) as workers:
        list(workers.map(pulse.update,[pulse.BOARD,'家庭教育','运动','留学教育','高校动态']))
    data=pulse.read()['data']
    rows={}
    def add(r):
        if re.search(r'(的主页|个人主页|个人空间|个人资料|的抖音号|的抖音主页|抖音用户主页|的全部作品|的个人中心)(?:[ _|·-].*)?$',r['t'].strip()):return
        if r['p']=='微博热搜':r['p']='微博'
        key=(r['p'],r['t'] if r.get('rank') or r['p']==WX else r['u'])
        if urlsplit(r['u']).scheme in ('http','https') and 0<=time.time()-r['d']<604800:rows.setdefault(key,r)
    for r in extras():add(r)
    for group in dedicated()+list(topics.values())+indexed_rows:
        for r in group:add(r)
    for group,d in data.items():
        for r in d['rows']:add(r)
    old={}
    repo=os.getenv('GITHUB_REPOSITORY','')
    if repo:
        try:
            owner,name=repo.split('/')
            old=json.loads(read(f'https://{owner}.github.io/{name}/feed.json'))
        except Exception:pass
    current={p:sum(r['p']==p for r in rows.values()) for p in list(sources)+['微信公众号','Google 新闻','中国新闻网','必应新闻']}
    print('Current',current)
    print('Ranked',{k:len(v) for k,v in topics.items()})
    at=int(time.time()) if rows else old.get('at',0)
    for r in old.get('rows',[]):add(r)
    print('WeChat verified',[(name,sum(r['p']==WX and name in r['s'] for r in rows.values())) for name in focus])
    feed=dict(at=at,bad=[p for p,n in current.items() if not n],current=current,rows=sorted(rows.values(),key=lambda r:-r['d'])[:11000])
    describe(feed['rows'])
    (dest/'feed.json').write_text(json.dumps(feed,ensure_ascii=False))
    print('Articles',len(feed['rows']),'with views',sum('views' in x for x in feed['rows']),'with summary',sum(bool(x.get('summary')) for x in feed['rows']))
if __name__=='__main__':build()
