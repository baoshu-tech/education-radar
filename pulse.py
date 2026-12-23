import datetime as dt, time, json, re, html, threading, webbrowser, sys, os
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
from urllib.parse import urlencode,urlsplit,parse_qs
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
HOME=Path.home()/'.pulse-desk'
CN=dt.timezone(dt.timedelta(hours=8))
DEFAULT=['留学教育','家庭教育']
GROUPS={'留学教育':'留学 留学生 海外升学 国际教育 港校 雅思 托福 国际学校 世界大学排名 留学签证','家庭教育':'家庭教育 亲子 家长 家庭关系 青春期 育儿 儿童心理 青少年心理 手机成瘾','运动':'体育 足球 篮球 运动会 网球 乒乓球 马拉松 羽毛球 运动','高校动态':'高校 大学 学院 招生简章'}
GROUPS['体育']=GROUPS['运动']
lock=threading.RLock()
pool=ThreadPoolExecutor(10)
def read():
    return json.loads((HOME/'state.json').read_text()) if (HOME/'state.json').exists() else dict(topics=DEFAULT,clock='08:00',data={},daily='')
def write(s):
    HOME.mkdir(exist_ok=True,mode=0o700)
    p=HOME/'temp.json'
    p.write_text(json.dumps(s,ensure_ascii=False))
    p.replace(HOME/'state.json')
def clean(x):
    return html.unescape(re.sub('<[^>]*>','',x or '')).strip()
def stamp(d):
    try:
        t=parsedate_to_datetime(d)
        if t.tzinfo is None and d.endswith("-0000"): t=t.replace(tzinfo=dt.timezone.utc)
    except Exception: t=dt.datetime.fromisoformat(d.replace('Z','+00:00'))
    return int((t if t.tzinfo else t.replace(tzinfo=CN)).timestamp())
def parse(raw,name,terms=None,kind=''):
    root=ET.fromstring(raw)
    if root.find('channel') is None: raise ValueError('非 RSS')
    out=[]
    for it in root.findall('.//item'):
        title=clean(it.findtext('title'))
        link=(it.findtext('link') or '').strip()
        src=clean(it.findtext('source')) or next((clean(k.text) for k in it if k.tag.endswith('Source')),name)
        if name=='Google 新闻' and ' - ' in title:
            title,src=title.rsplit(' - ',1)
        try: ts=stamp(it.findtext('pubDate') or it.findtext('{http://purl.org/dc/elements/1.1/}date'))
        except Exception: continue
        if not title or not re.match('^https?://',link) or not 0<=time.time()-ts<=604800: continue
        if terms and not any(w.lower() in title.lower() for w in terms): continue
        count=len(re.findall(r'<a\s',it.findtext('description') or '',re.I)) if name=='Google 新闻' else 0
        desc=it.findtext('description') or ''
        summary=clean(desc).replace(title,'',1).strip(' -…　') if name!='Google 新闻' else ''
        if name=='Google 新闻':
            links=[clean(v) for v in re.findall(r'<a\b[^>]*>(.*?)</a>',desc,re.I|re.S)]
            alt=next((x for x in links if len(x)>10 and x!=title and title not in x and x not in title),'')
            if alt:summary='相关报道提到「'+alt+'」'
        out.append(dict(t=title,u=link,summary=summary[:220],p=name,s=src,d=ts,f=kind or ('视频' if re.search('视频|直播|Vlog',title,re.I) else '图文'),n=max(1,count)))
    return out
BOARD='教育热点综合榜'
QUERIES=['留学生 OR 留学 OR 海外大学生 OR 海外求学 OR 海归',
         '升学 OR 高考 OR 中考 OR 择校 OR 考研 OR 保研 OR 录取',
         '教育 OR 家长 OR 校园 OR 教师 OR 小学生 OR 亲子',
         '英语 OR 英文 OR 雅思 OR 托福 OR 外语 OR 四六级',
         '(留学生 OR 大学生 OR 海归) (摆摊 OR 兼职 OR 月入 OR 创业 OR 打工 OR 租房)',
         '(学生 OR 老师 OR 家长) (走红 OR 热议 OR 吐槽 OR 逆袭 OR 冲突)',
         '(英语 OR 英文) (摊主 OR 外卖 OR 导游 OR 直播 OR 走红 OR 口语)',
         '(留学生 OR 大学生 OR 高考 OR 英语) (site:bilibili.com OR site:sohu.com OR site:163.com OR site:thepaper.cn)']
def social(raw):
    items=json.loads(raw)['data']['realtime']
    rows=[]
    for it in items:
        title=it.get('word') or it.get('note')
        try: ts=int(it['onboard_time'])
        except Exception: continue
        if not title or not 0<=time.time()-ts<=604800:continue
        rows.append(dict(t=title,u='https://s.weibo.com/weibo?'+urlencode({'q':'#'+title+'#'}),p='微博热搜',s='微博',d=ts,f='话题',n=1))
    if items and not rows: raise ValueError('缺少上榜时间')
    return rows
def get(job):
    name,url,terms,kind=job
    try:
        with urlopen(Request(url,headers={'User-Agent':'PulseDesk/1.0 RSS Reader','Accept':'application/rss+xml, application/xml, */*'}),timeout=9) as f:
            if name=="微博热搜": return name,social(f.read(4000000)),True
            return name,parse(f.read(4000000),name,terms,kind),True
    except Exception: return name,[],False
guard=threading.Lock()
pending={}
def update(q):
    with guard:
        other=pending.get(q)
        if not other: pending[q]=threading.Event()
    if other:
        other.wait()
        return
    try: collect(q)
    finally:
        with guard: pending.pop(q).set()
def collect(q):
    words=GROUPS.get(q,q).split() if q in GROUPS else [q]
    jobs=[('Google 新闻','https://news.google.com/rss/search?'+urlencode(dict(q=' OR '.join(words)+' when:7d',hl='zh-CN',gl='CN',ceid='CN:zh-Hans')),None,''),
    ('必应新闻','https://www.bing.com/news/search?'+urlencode(dict(q=' OR '.join(words[:5]),format='rss',setlang='zh-cn',cc='cn')),None,'')]
    for c in ['sports' if q in ('运动','体育') else 'edu','society','importnews','sp','photo']:
        jobs.append(('中国新闻网','https://www.chinanews.com.cn/rss/'+c+'.xml',None if c=='sports' else words,{'sp':'视频','photo':'图集'}.get(c,'')))
    if q==BOARD:
        jobs=[('微博热搜','https://weibo.com/ajax/side/hotSearch',None,'')]
        for query in QUERIES:
            jobs.extend([('Google 新闻','https://news.google.com/rss/search?'+urlencode(dict(q=query+' when:7d',hl='zh-CN',gl='CN',ceid='CN:zh-Hans')),None,''),
                         ('必应新闻','https://www.bing.com/news/search?'+urlencode(dict(q=query,format='rss',cc='cn',setlang='zh-cn')),None,'')])
        for channel,fmt in [('edu',''),('society',''),('chinese',''),('sp','视频'),('photo','图集')]:
            jobs.append(('中国新闻网','https://www.chinanews.com.cn/rss/'+channel+'.xml',None,fmt))
    rows=[]; ok=[]; bad=[]
    for name,items,fine in pool.map(get,jobs):
        (ok if fine else bad).append(name)
        rows.extend(items)
    with lock:
        s=read(); data=s['data']; old=data.get(q,{})
        seen={}
        for r in rows+old.get('rows',[]):
            if time.time()-r['d']<604800: seen.setdefault((r['p'],r['u']) if q==BOARD else r['u'],r)
        data[q]=dict(rows=sorted(seen.values(),key=lambda x:-x['d'])[:2500 if q==BOARD else 600],ok=sorted(set(ok)),bad=sorted(set(bad)),at=int(time.time()) if ok else old.get('at',0))
        for k in list(data):
            if len(data)>35 and k not in s['topics']+[q,BOARD]: del data[k]
        write(s)
def tick():
    while True:
        try:
            now=dt.datetime.now(CN)
            with lock: s=read()
            key='v2'+now.strftime('%Y-%m-%d')+s['clock']
            if now.strftime('%H:%M')>=s['clock'] and s['daily']!=key:
                for q in dict.fromkeys([BOARD]+s['topics']): update(q)
                with lock:
                    cur=read()
                    if all(cur['data'].get(q,{}).get('ok') for q in [BOARD]+s['topics']): cur['daily']=key;write(cur)

                if cur['daily']!=key: time.sleep(870)
        except Exception as e: print(e)
        time.sleep(30)
HOST='127.0.0.1:18767'
class API(BaseHTTPRequestHandler):
    def reply(self,obj,typ='application/json'):
        self.send_response(200);self.send_header('Content-Type',typ+'; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers()
        self.wfile.write(obj if isinstance(obj,bytes) else json.dumps(obj).encode())
    def do_GET(self):
        if self.headers.get('Host')!=HOST:return self.send_error(403)
        if self.path=='/':return self.reply((ROOT/'index.html').read_bytes(),'text/html')
        if self.path=='/state':
            with lock: s=read()
            return self.reply(s)
        self.send_error(404)
    def do_POST(self):
        if self.headers.get('Origin')!='http://'+HOST or self.headers.get('Host')!=HOST or self.headers.get('X-Pulse')!='1':return self.send_error(403)
        payload=json.loads(self.rfile.read(min(4096,int(self.headers['Content-Length']))))
        qs=payload['topics']
        if not 1<=len(qs)<=10 or any(not 0<len(q.strip())<=60 for q in qs):return self.send_error(400)
        if self.path=='/save' and re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',payload['clock']):
            with lock:
                s=read();s.update(topics=qs,clock=payload['clock']);write(s)
        elif self.path=='/search':
            with ThreadPoolExecutor(3) as workers:list(workers.map(update,qs))
        else:return self.send_error(400)
        self.reply(True)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',18767),API)
    threading.Thread(target=tick,daemon=True).start()
    if '--quiet' not in sys.argv:webbrowser.open('http://'+HOST)
    server.serve_forever()
