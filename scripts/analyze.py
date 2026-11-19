import json,re,glob,collections
A={}
for f in sorted(glob.glob('a*.json')):
    for i in json.load(open(f))['data']['issues']:
        fl=i['fields']; A[i['key']]=dict(s=fl['summary'].strip(),t=fl['issuetype']['name'],lvl=fl['issuetype'].get('hierarchyLevel'),p=(fl.get('parent') or {}).get('key'),st=fl['status']['name'])
rows=[l.rstrip('\n').split('\t') for l in open('all.tsv',encoding='utf-8')]
def strip(s): return re.sub(r'^\s*(\[[^\]]*\]\s*)*','',s).strip()   # drop leading [SysRS][SIDxxxx] tags
def norm(s): return re.sub(r'[^0-9a-z가-힣&/]','',s.lower())
pat=re.compile(r'^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*\[([^\]]*)\]\s*(.*)$',re.I)
pat1=re.compile(r'^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*(?!\[)(.*)$',re.I)
res=collections.defaultdict(list)
for k,title,ag,other in rows:
    if not ag: continue
    srs=re.search(r'AGSRS-\d+',ag).group(0)
    s=A.get(srs)
    if not s: res['srs_missing'].append((k,title,srs)); continue
    ep=A.get(s['p']) if s['p'] else None
    fe=A.get(ep['p']) if ep and ep['p'] else None
    E=strip(ep['s']) if ep else None; F=strip(fe['s']) if fe else None
    info=dict(k=k,title=title.strip(),srs=srs,srs_st=s['st'],srs_t=s['t'],ep=s['p'],E=E,fe=ep['p'] if ep else None,F=F,lt=ag.split(':')[0])
    m=pat.match(title)
    if not m:
        m1=pat1.match(title)
        res['onetag' if m1 else 'badformat'].append(info); continue
    t1,t2=m.group(1).strip(),m.group(2).strip()
    info.update(t1=t1,t2=t2)
    if E is None or F is None: res['nohier'].append(info); continue
    ok1,ok2=norm(t1)==norm(F),norm(t2)==norm(E)
    ex1,ex2=t1==F,t2==E
    if ok1 and ok2:
        res['ok' if ex1 and ex2 else 'cosmetic'].append(info)
    else:
        info.update(bad1=not ok1,bad2=not ok2); res['mismatch'].append(info)
for c,v in res.items(): print(c,len(v))
json.dump(res,open('res.json','w'),ensure_ascii=False,indent=1)
