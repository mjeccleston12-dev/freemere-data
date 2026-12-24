#!/usr/bin/env python3
"""Scottish Water overflow poller. Polls Scottish Water's near real-time overflow API (open data; cite Scottish Water
as the source), keeps an event log in STATE, and writes scot_live.json and scot_ev.json for the site, in the same
shapes as live.json and ev.json. Run hourly; Scottish Water updates the feed about every 60 minutes."""
import json, os, sys, time, datetime, urllib.request, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get('STATE', os.path.join(os.getcwd(), 'scot_state')); OUT = os.environ.get('OUT', os.getcwd())
API = 'https://api.scottishwater.co.uk/overflow-event-monitoring/v1/near-real-time'
sys.path.insert(0, HERE)
from merge_events import merge
def get():
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(API, headers={'User-Agent': 'freemere-data poller'}), timeout=120) as r: return json.load(r)
        except Exception:
            if k == 2: raise
            time.sleep(20 * (k + 1))
def T(v):
    try: return pd.Timestamp(v).tz_convert(None) if v else pd.NaT
    except Exception: return pd.NaT
os.makedirs(STATE, exist_ok=True)
ev_path = os.path.join(STATE, 'events.csv'); mt_path = os.path.join(STATE, 'meta.json')
EV = {}
if os.path.exists(ev_path):
    for r in pd.read_csv(ev_path, dtype=str).itertuples(): EV[(r.id, r.start)] = r.end if isinstance(r.end, str) else ''
meta = json.load(open(mt_path)) if os.path.exists(mt_path) else {}
d = get(); R = d.get('results', [])
TS = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
ST = {'OF': 1, 'RO': 0, 'NO': 0, 'DA': -1}
latest = {}
for r in R:
    uid = 'SCW' + (r.get('ASSET_ID') or '')
    if uid == 'SCW': continue
    code = (r.get('OVERFLOW_STATUS_DESCRIPTION') or '')[:2]; s = ST.get(code, -1)
    cs, ce = T(r.get('OVERFLOW_START_DATETIME')), T(r.get('OVERFLOW_END_DATETIME'))
    ps, pe = T(r.get('OVERFLOW_START_DATETIME_PREVIOUS')), T(r.get('OVERFLOW_END_DATETIME_PREVIOUS'))
    for a, b, open_ in [(ps, pe, False), (cs, ce, s == 1)]:
        if pd.isna(a): continue
        k = (uid, a.isoformat()); end = '' if open_ or pd.isna(b) or b < a else b.isoformat()
        if k not in EV or (end and not EV[k]): EV[k] = end
    since = cs if s == 1 else (ce if pd.notna(ce) else pd.NaT)
    latest[uid] = [s, since, cs if pd.notna(cs) else ps]
E = pd.DataFrame([dict(id=k[0], start=k[1], end=v) for k, v in EV.items()], columns=['id', 'start', 'end']).sort_values(['id', 'start'])
E.to_csv(ev_path, index=False)
meta.setdefault('first_poll', TS); meta['last_poll'] = TS; meta['source_updated'] = d.get('last_updated', '')
json.dump(meta, open(mt_path, 'w'), indent=1)
now = pd.Timestamp(TS).tz_convert(None)
E['co'] = 'SCW'; E['s'] = pd.to_datetime(E.start, format='ISO8601'); E['e'] = pd.to_datetime(E.end.where(E.end.astype(str).str.len() > 3), format='ISO8601', errors='coerce')
M = merge(E[E.s >= '2026-10-01']) if len(E) else pd.DataFrame(columns=['id', 's', 'e', 'co'])
M['h'] = ((M.e.fillna(now) - M.s).dt.total_seconds() / 3600).clip(lower=0)
since1 = M.groupby('id').agg(n=('s', 'size'), h=('h', 'sum'))
f = lambda t: None if pd.isna(t) else t.strftime('%Y-%m-%d %H:%M')
live = {u: [v[0], f(v[1]), f(v[2]), int(since1.n.get(u, 0)), round(float(since1.h.get(u, 0)), 1)] for u, v in latest.items()}
first = pd.Timestamp(meta['first_poll']).tz_convert(None)
json.dump(dict(meta=dict(snapshot=now.strftime('%H:%M on %d %B %Y').lstrip('0'), recording_since=first.strftime('%d %B %Y').lstrip('0'), source='Scottish Water'), live=live),
          open(os.path.join(OUT, 'scot_live.json'), 'w'), separators=(',', ':'))
base = pd.Timestamp('2026-11-01'); ids = set()
bw = os.path.join(OUT, 'bw.json')
if os.path.exists(bw):
    for b in json.load(open(bw))['bw']:
        if b.get('scot'): ids |= {o['id'] for o in b['ov']}
M = M[(M.id.isin(ids)) & (M.e.isna() | (M.e >= base))]
ev = {}
for r in M.sort_values('s').itertuples():
    ev.setdefault(r.id, []).append([int((r.s - base).total_seconds() // 60), -1 if pd.isna(r.e) else int((r.e - base).total_seconds() // 60)])
json.dump(dict(base='2026-11-01T00:00', ev=ev), open(os.path.join(OUT, 'scot_ev.json'), 'w'), separators=(',', ':'))
with open(os.path.join(STATE, 'poll.log'), 'a') as fh: fh.write(f"{TS} monitors {len(latest)} events {len(E)}\n")
print(f"scot {TS}: monitors {len(latest)}, spilling {sum(1 for v in latest.values() if v[0]==1)}, events {len(E)}, ev overflows {len(ev)}")
