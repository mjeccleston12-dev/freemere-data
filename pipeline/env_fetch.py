#!/usr/bin/env python3
"""Daily: Environment Agency pollution risk forecasts for every bathing water, and the latest river level at the
gauge matched to each river bathing water (gauges.json). Writes env.json for the site (Open Government Licence)."""
import json, os, time, datetime, urllib.request, concurrent.futures as cf
HERE=os.path.dirname(os.path.abspath(__file__))
def get(u):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(u,timeout=90))
        except Exception: time.sleep(5*(i+1))
    return None
v=lambda o:o.get('_value') if isinstance(o,dict) else o
risk={};heavy=[]
U='https://environment.data.gov.uk/doc/bathing-water.json?_pageSize=100&_page=%d&_properties=latestRiskPrediction.riskLevel.name,latestRiskPrediction.expiresAt,latestRiskPrediction.publishedAt,eubwidNotation,waterQualityImpactedByHeavyRain'
with cf.ThreadPoolExecutor(6) as ex: pages=list(ex.map(lambda p:get(U%p),range(6)))
for r in pages:
    if not r: continue
    for x in r['result']['items']:
        i=x.get('eubwidNotation')
        if not i: continue
        if x.get('waterQualityImpactedByHeavyRain') in (True,'true'): heavy.append(i)
        lp=x.get('latestRiskPrediction')
        if isinstance(lp,dict):
            rl=lp.get('riskLevel');rl=v(rl.get('name')) if isinstance(rl,dict) else None
            risk[i]=[rl,v(lp.get('publishedAt')),v(lp.get('expiresAt'))]
lev={}
G=json.load(open(os.path.join(HERE,'gauges.json')))['gauges']
cut=(datetime.datetime.utcnow()-datetime.timedelta(days=2)).isoformat()
def one(item):
    i,g=item
    sid=g['m'].replace('http:','https:').split('/measures/')[0]+'/stations/'+g['m'].split('/measures/')[1].split('-level')[0]
    r=get(sid)
    try:
        ms=r['items']['measures'];ms=ms if isinstance(ms,list) else [ms]
        best=None
        for m in ms:
            lr=m.get('latestReading') if isinstance(m,dict) else None
            if m.get('parameter')!='level' or m.get('qualifier')!='Stage' or not isinstance(lr,dict) or 'value' not in lr: continue
            if best is None or lr['dateTime']>best['dateTime']: best=lr
        if best and best['dateTime']>=cut: return i,[g['st'],g['river'],g['km'],round(float(best['value']),3),best['dateTime'][:16],g['lo'],g['hi']]
    except Exception: pass
    return i,None
with cf.ThreadPoolExecutor(8) as ex:
    for i,l in ex.map(one,G.items()):
        if l: lev[i]=l
json.dump(dict(at=datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'),risk=risk,heavy=heavy,level=lev),open(os.path.join(HERE,'env.json'),'w'),separators=(',',':'))
inc=sum(1 for r in risk.values() if r[0] and r[0]!='normal' and r[2] and r[2]>datetime.datetime.utcnow().isoformat())
hi=sum(1 for l in lev.values() if l[3]>l[6])
print('env: risk forecasts',len(risk),'current warnings',inc,'heavy-rain waters',len(heavy),'gauges',len(lev),'high',hi)
