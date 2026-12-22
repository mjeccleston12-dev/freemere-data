#!/usr/bin/env python3
"""Writes ev.json for the Dipper site: spill start and end times since 1 November 2026 for every
storm overflow that can reach a bathing water (ids in ev_ids.txt). Run after build_live.py."""
import json, os, pandas as pd
HERE=os.path.dirname(os.path.abspath(__file__))
ids=set(open(os.path.join(HERE,'ev_ids.txt')).read().split())
E=pd.read_csv(os.path.join(HERE,'events.csv'),dtype=str);E=E[E.id.isin(ids)]
E['s']=pd.to_datetime(E.start,format='ISO8601');E['e']=pd.to_datetime(E.end,format='ISO8601',errors='coerce')
from merge_events import merge  # repeated "started" alerts for one spill are merged (see merge_events.py)
E=merge(E[E.s>=pd.Timestamp('2026-10-01')])
base=pd.Timestamp('2026-11-01');E=E[E.e.isna()|(E.e>=base)]
ev={}
for r in E.sort_values('s').itertuples():
    ev.setdefault(r.id,[]).append([int((r.s-base).total_seconds()//60),-1 if pd.isna(r.e) else int((r.e-base).total_seconds()//60)])
json.dump(dict(base='2026-11-01T00:00',ev=ev),open(os.path.join(HERE,'ev.json'),'w'),separators=(',',':'))
print('ev: overflows',len(ev),'events',sum(len(v) for v in ev.values()))
