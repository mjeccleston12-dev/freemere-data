#!/usr/bin/env python3
"""Cloud overflow poller (replaces overflow_poller/poll_overflows.sh on the Mac).
Polls the public storm overflow feeds (Stream, CC BY 4.0) and folds each poll straight into the
event log, so no raw snapshots need keeping. Same parsing rules as build_live.py on the Mac.
State lives in STATE (default ./state): events.csv, latest.json, meta.json.
Welsh Water (DCW) is left out until its reuse terms are confirmed."""
import json, os, sys, time, datetime, urllib.request, pandas as pd

STATE = os.environ.get('STATE', os.path.join(os.getcwd(), 'state'))
FEEDS = [
    ('ANG', 'https://services3.arcgis.com/VCOY1atHWVcDlvlJ/arcgis/rest/services/stream_service_outfall_locations_view/FeatureServer', 'ObjectId'),
    ('SVT', 'https://services1.arcgis.com/NO7lTIlnxRMMG9Gw/arcgis/rest/services/Severn_Trent_Water_Storm_Overflow_Activity/FeatureServer', 'OBJECTID'),
    ('SWW', 'https://services-eu1.arcgis.com/OMdMOtfhATJPcHe3/arcgis/rest/services/NEH_outlets_PROD/FeatureServer', 'ObjectId'),
    ('SOU', 'https://services-eu1.arcgis.com/6qJmARkS2dt2IjVA/arcgis/rest/services/SouthernWater_StormOverflowActivity_PROD_view/FeatureServer', 'OBJECTID'),
    ('THA', 'https://services2.arcgis.com/g6o32ZDQ33GpCIu3/arcgis/rest/services/Thames_Water_Storm_Overflow_Activity_(Production)_view/FeatureServer', 'OBJECTID'),
    ('UU', 'https://services5.arcgis.com/5eoLvR0f8HKb7HWP/arcgis/rest/services/United_Utilities_Storm_Overflow_Activity/FeatureServer', 'OBJECTID'),
    ('WSX', 'https://services.arcgis.com/3SZ6e0uCvPROr4mS/arcgis/rest/services/Wessex_Water_Storm_Overflow_Activity/FeatureServer', 'OBJECTID'),
    ('NWL', 'https://services-eu1.arcgis.com/MSNNjkZ51iVh8yBj/arcgis/rest/services/Northumbrian_Water_Storm_Overflow_Activity_2_view/FeatureServer', 'OBJECTID'),
    ('STC', 'https://services-eu1.arcgis.com/zat3uNEZelYVksuM/arcgis/rest/services/STREAM_Data/FeatureServer', 'OBJECTID'),
    ('YKS', 'https://services-eu1.arcgis.com/1WqkK5cDKUbF0CkH/arcgis/rest/services/Yorkshire_Water_Storm_Overflow_Activity/FeatureServer', 'OBJECTID'),
]

def ms(v):
    try: return pd.Timestamp(int(v), unit='ms') if v not in (None, '') else pd.NaT
    except Exception: return pd.NaT

def get(u):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'freemere-data poller'}), timeout=90) as r:
                d = json.load(r)
            if 'error' in d: raise RuntimeError(d['error'])
            return d
        except Exception as e:
            if k == 2: raise
            time.sleep(10 * (k + 1))

def fetch(url, oid):
    feats, off = [], 0
    while True:
        d = get(f"{url}/0/query?where=1%3D1&outFields=*&f=json&returnGeometry=false&orderByFields={oid}&resultRecordCount=1000&resultOffset={off}")
        f = d.get('features', []); feats += f
        if len(f) < 1000: return feats
        off += 1000

os.makedirs(STATE, exist_ok=True)
ev_path = os.path.join(STATE, 'events.csv'); lt_path = os.path.join(STATE, 'latest.json'); mt_path = os.path.join(STATE, 'meta.json')
EV = {}
if os.path.exists(ev_path):
    for r in pd.read_csv(ev_path, dtype=str).itertuples():
        EV[(r.id, r.start)] = [r.co, r.end if isinstance(r.end, str) else '']
latest = json.load(open(lt_path)) if os.path.exists(lt_path) else {}
meta = json.load(open(mt_path)) if os.path.exists(mt_path) else {}
# One-off import: events from another log (the Mac's events.csv) are merged in once, by the file's hash.
BF = os.environ.get('BACKFILL', '')
if BF and os.path.exists(BF):
    import hashlib
    h = hashlib.sha256(open(BF, 'rb').read()).hexdigest()[:16]
    if h not in meta.get('backfilled', []):
        nb = len(EV)
        for r in pd.read_csv(BF, dtype=str).itertuples():
            k, end = (r.id, r.start), (r.end if isinstance(r.end, str) else '')
            if k not in EV or (end and not EV[k][1]): EV[k] = [r.co, end]
        meta.setdefault('backfilled', []).append(h)
        print(f'backfill {os.path.basename(BF)}: +{len(EV) - nb} events')
TS =datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
ok, failed, n0 = [], [], len(EV)
for co, url, oid in FEEDS:
    try: feats = fetch(url, oid)
    except Exception as e:
        failed.append(f'{co} ({str(e)[:80]})'); continue
    for ft in feats:
        a = {k.lower(): v for k, v in ft['attributes'].items()}
        uid = a.get('id')
        if not uid: continue
        st = a.get('status'); ss = ms(a.get('statusstart')); ls = ms(a.get('latesteventstart')); le = ms(a.get('latesteventend', a.get('latesteventfinish')))
        latest[uid] = [co, st, None if pd.isna(ss) else ss.isoformat(), None if pd.isna(ls) else ls.isoformat(), TS]
        if pd.notna(ls):
            k = (uid, ls.isoformat()); end = le.isoformat() if pd.notna(le) and le >= ls else ''
            if k not in EV or (end and not EV[k][1]): EV[k] = [co, end]
        if st == 1 and pd.notna(ss):
            k = (uid, ss.isoformat())
            if k not in EV: EV[k] = [co, '']
    ok.append(co)
if ok:
    E = pd.DataFrame([dict(id=k[0], start=k[1], co=v[0], end=v[1]) for k, v in EV.items()]).sort_values(['id', 'start'])
    E.to_csv(ev_path, index=False)
    json.dump(latest, open(lt_path, 'w'), separators=(',', ':'))
    meta.setdefault('first_poll', TS); meta['last_poll'] = TS
    meta['last_ok'] = {**meta.get('last_ok', {}), **{c: TS for c in ok}}
json.dump(meta, open(mt_path, 'w'), indent=1)
with open(os.path.join(STATE, 'poll.log'), 'a') as fh:
    fh.write(f"{TS} ok {len(ok)} failed {len(failed)} {' '.join(failed)} new_events {len(EV) - n0}\n")
print(f"poll {TS}: {len(ok)} feeds ok, failed: {', '.join(failed) or 'none'}, events {len(EV)} (+{len(EV) - n0}), monitors {len(latest)}")
sys.exit(1 if not ok else 0)
