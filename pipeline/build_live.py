#!/usr/bin/env python3
"""Cloud daily build (adapted from build_live.py on the Mac). Reads events.csv, latest.json and meta.json written by
poll.py (copied into this folder) and writes live.json, dash_companies.csv and dash_sites.csv exactly as before."""
import json, os, pandas as pd, numpy as np
HERE=os.path.dirname(os.path.abspath(__file__))
NAMES={'ANG':'Anglian Water','NWL':'Northumbrian Water','SOU':'Southern Water','STC':'ST Connect','SVT':'Severn Trent Water','SWW':'South West Water','THA':'Thames Water','UU':'United Utilities','WSX':'Wessex Water','YKS':'Yorkshire Water'}
T=lambda v:pd.Timestamp(v) if v else pd.NaT
E=pd.read_csv(os.path.join(HERE,'events.csv'),dtype=str)
meta=json.load(open(os.path.join(HERE,'meta.json')))
raw=json.load(open(os.path.join(HERE,'latest.json')))
now=max(pd.Timestamp(v[4]) for v in raw.values()).tz_localize(None)
# monitors not seen for 3 days have left the feeds (the Mac kept them only while their snapshots were on disk)
latest={u:dict(co=v[0],s=v[1],since=T(v[2]),last=T(v[3]),polled=v[4]) for u,v in raw.items() if (now-pd.Timestamp(v[4]).tz_localize(None))<=pd.Timedelta(days=3)}
E=E.fillna({'end':''})
E['s']=pd.to_datetime(E.start,format='ISO8601'); E['e']=pd.to_datetime(E.end.where(E.end.astype(str).str.len()>3),format='ISO8601',errors='coerce')
from merge_events import merge  # repeated "started" alerts for one spill are merged (see merge_events.py)
M=merge(E[E.s>='2026-10-01'])
M['h']=((M.e.fillna(now)-M.s).dt.total_seconds()/3600).clip(lower=0)
since=M.groupby('id').agg(n=('s','size'),h=('h','sum'))
live={u:[v['s'],None if pd.isna(v['since']) else v['since'].strftime('%Y-%m-%d %H:%M'),None if pd.isna(v['last']) else v['last'].strftime('%Y-%m-%d %H:%M'),
        int(since.n.get(u,0)),round(float(since.h.get(u,0)),1)] for u,v in latest.items()}
first=meta.get('first_poll','')
json.dump(dict(meta=dict(snapshot=now.strftime('%H:%M on %d %B %Y').lstrip('0'),recording_since=pd.Timestamp(first).tz_localize(None).strftime('%d %B %Y').lstrip('0') if first else ''),live=live),
          open(os.path.join(HERE,'live.json'),'w'),separators=(',',':'))
# dashboard files
L=pd.DataFrame([dict(id=u,**v) for u,v in latest.items()]); L=L[L.co!='STC']
L['days_in_status']=(now-L.since).dt.total_seconds()/86400; L['days_since_event']=(now-L['last']).dt.total_seconds()/86400
N=pd.read_csv(os.path.join(HERE,'nat_static.csv')).set_index('unique_id'); C=pd.read_csv(os.path.join(HERE,'comp_static.csv')).set_index('company')
rows=[]
for co,g in L.groupby('co'):
    nm=NAMES[co]; c=C.loc[nm] if nm in C.index else None
    rows.append(dict(company=nm,monitors=len(g),offline_now=int((g.s==-1).sum()),offline_over_30_days=int(((g.s==-1)&(g.days_in_status>30)).sum()),offline_over_90_days=int(((g.s==-1)&(g.days_in_status>90)).sum()),
      spilling_now=int((g.s==1).sum()),spilling_over_7_days=int(((g.s==1)&(g.days_in_status>7)).sum()),no_event_in_12_months=int((g['last'].isna()|(g.days_since_event>365)).sum()),
      overflows_in_2024_26_history=None if c is None else int(c.overflows_in_2024_26_history),with_dry_weather_spills=None if c is None else int(c.with_dry_weather_spills),
      with_5plus_dry_weather_spills=None if c is None else int(c.with_5plus_dry_weather_spills),monitor_review_flag_2025=None if c is None else int(c.monitor_review_flag_2025),
      low_operation_2025=None if c is None else int(c.low_operation_2025),feed_ids_in_history_pct=round(100*g.id.isin(N.index).mean(),1),as_of=now.strftime('%Y-%m-%d %H:%M GMT')))
pd.DataFrame(rows).sort_values('company').to_csv(os.path.join(HERE,'dash_companies.csv'),index=False)
L['company']=L.co.map(NAMES); L['site']=L.id.map(N.site).fillna('').str.title()
def issue(df,kind):
    return pd.DataFrame(dict(company=df.company,id=df.id,site=df.site,receiving_water='',issue=kind,since=df.since.dt.strftime('%Y-%m-%d'),days=df.days_in_status.astype(int),
        spills_2025=df.id.map(N.counted_spills_2025),dry_weather_2024_26=df.id.map(N.credible_dry_total)))
I=pd.concat([issue(L[(L.s==-1)&(L.days_in_status>30)],'Offline over 30 days'),issue(L[(L.s==1)&(L.days_in_status>7)],'Spilling over 7 days')])
d=N[N.credible_dry_total>=5]
I=pd.concat([I,pd.DataFrame(dict(company=d.company,id=d.index,site=d.site.str.title(),receiving_water='',issue='5 or more dry-weather spills, 2024 to 2026',since='',days=None,spills_2025=d.counted_spills_2025,dry_weather_2024_26=d.credible_dry_total))])
I.to_csv(os.path.join(HERE,'dash_sites.csv'),index=False)
print('monitors',len(latest),'monitors',len(latest),'events',len(E),'since 1 Oct',int((E.s>="2026-10-01").sum()),'at',now)
