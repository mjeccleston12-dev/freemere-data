"""Daily spill outlook for Dipper. Runs on the Mac after build_live.py.
Reads outlook_static.csv, hgb.npz and live.json from this folder, fetches forecast
rain from Open-Meteo, and writes outlook.json. Needs only numpy and pandas."""
import json, time, urllib.request, datetime as dt, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

def predict(M, Xm):
    Xm = np.asarray(Xm, float); n = len(Xm); raw = np.full(n, float(M['base'][0]))
    v, ft, th, ml, L, R, lf, off = M['value'], M['feat'], M['thr'], M['mleft'], M['left'], M['right'], M['leaf'].astype(bool), M['off']
    rows = np.arange(n)
    for t in range(len(off) - 1):
        o = off[t]; node = np.zeros(n, int)
        while True:
            g = o + node; act = ~lf[g]
            if not act.any(): break
            gi = g[act]; x = Xm[rows[act], ft[gi]]
            goL = np.where(np.isnan(x), ml[gi].astype(bool), x <= th[gi])
            node[act] = np.where(goL, L[gi], R[gi])
        raw += v[o + node]
    return 1 / (1 + np.exp(-raw))

z = np.load('hgb.npz'); M = {k: z[k] for k in z.files}; X = [str(x) for x in M['X']]
S = pd.read_csv('outlook_static.csv', index_col='uid')
live = json.load(open('live.json'))['live']
print("start",flush=True); t0=time.time()
cells = sorted(set(zip(S.lat, S.lon)))
rain = {}
for i in range(0, len(cells), 200):
    b = cells[i:i + 200]
    u = ("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(f"{a:.1f}" for a, _ in b) +
         "&longitude=" + ",".join(f"{o:.1f}" for _, o in b) +
         "&daily=precipitation_sum&past_days=31&forecast_days=3&models=ukmo_seamless&timezone=Europe/London")
    for k in range(4):
        try:
            r = json.load(urllib.request.urlopen(u, timeout=60)); break
        except Exception as e:
            if k == 3: sys.exit(f"Open-Meteo failed: {e}")
            time.sleep(10 * (k + 1))
    for c, x in zip(b, r):
        rain[c] = pd.Series(x['daily']['precipitation_sum'], index=pd.to_datetime(x['daily']['time']), dtype=float)
    time.sleep(0.5)

print("fetched",round(time.time()-t0),flush=True)
# Dry-weather check: overflows spilling now, or that started a spill in the last two days, where the
# modelled rain at the overflow was under 1 mm on the start day and the two days before, and under 20 mm
# over the fortnight before that (so wet-winter groundwater spills are not flagged). Each candidate is then
# checked against every Environment Agency rain gauge within 10 km and the Met Office 1 km radar
# (rain_gauges.py, radar.py) and kept only when the measured rain confirms it was dry, because the modelled rain can miss a local band of rain.
cand = {}
today = pd.Timestamp(dt.date.today())
for u, r in S.iterrows():
    x = live.get(u)
    if not x: continue
    st = x[1] if x[0] == 1 and x[1] else (x[2] if x[2] else None)
    if not st: continue
    t = pd.Timestamp(st[:10])
    if x[0] != 1 and (today - t).days > 2: continue
    s = rain.get((r.lat, r.lon))
    if s is None: continue
    r3 = s[(s.index >= t - pd.Timedelta(days=2)) & (s.index <= t)]
    a14 = s[(s.index >= t - pd.Timedelta(days=16)) & (s.index < t - pd.Timedelta(days=2))]
    if len(r3) < 3 or r3.isna().any() or len(a14) < 10: continue
    if r3.sum() < 1.0 and a14.sum() < 20.0:
        cand[u] = (st, round(float(r3.sum()), 1), int(x[0] == 1))
print("dry: modelled rain gives", len(cand), "candidates", flush=True)
from rain_gauges import confirm
# exact positions of the overflows near bathing waters (from bw.json); others use the 0.1 degree rain grid
P = pd.read_csv('ov_coords.csv', index_col='uid') if os.path.exists('ov_coords.csv') else pd.DataFrame(columns=['lat', 'lon'])
pos = lambda u: (float(P.at[u, 'lat']), float(P.at[u, 'lon'])) if u in P.index else (float(S.at[u, 'lat']), float(S.at[u, 'lon']))
try:
    G = confirm({u: (*pos(u), c[0]) for u, c in cand.items()},
                log=lambda m: print(m, flush=True))
except Exception as e:
    print("dry: rain gauge check failed, so no overflows are flagged:", e, flush=True); G = {}
# [start, measured rain 3 days (mm, most of any gauge or the radar), the same for the fortnight before,
#  spilling now, gauges used, nearest gauge km, modelled rain 3 days (mm), radar 3 days (mm), radar fortnight (mm)]
dry = {u: [cand[u][0], g[0], g[1], cand[u][2], g[2], g[3], cand[u][1], g[4], g[5]] for u, g in G.items()}
print("dry:", len(dry), "overflows flagged by the dry-weather check", flush=True)
now = pd.Timestamp(dt.date.today()); days = [now + pd.Timedelta(days=1), now + pd.Timedelta(days=2)]
rows = []
for u, r in S.iterrows():
    s = rain[(r.lat, r.lon)]; x = live.get(u)
    sp = bool(x and (x[0] == 1 or (x[2] and str(x[2])[:10] == str(now.date()))))
    for k, d in enumerate(days):
        rows.append(dict(uid=u, k=k, rain=s.get(d, np.nan), rain_m1=s.get(d - pd.Timedelta(days=1), np.nan),
                         ant7=s[(s.index >= d - pd.Timedelta(days=7)) & (s.index < d)].sum(),
                         ant30=s[(s.index >= d - pd.Timedelta(days=30)) & (s.index < d)].sum(),
                         gw=np.nan, month=d.month, spill_m1=float(sp), gkm=r.gkm,
                         base=r.base, p_wet=r.p_wet, p_dry=r.p_dry, p_mid=r.p_mid, p_wet_onset=r.p_wet_onset, dryshare=r.dryshare))
T = pd.DataFrame(rows); print("rows",round(time.time()-t0),flush=True)
d1 = T[T.k == 0]; d2 = T[T.k == 1]
p1 = predict(M, d1[X].values)
a = d2.copy(); a['spill_m1'] = 1.0; b = d2.copy(); b['spill_m1'] = 0.0
p2 = p1 * predict(M, a[X].values) + (1 - p1) * predict(M, b[X].values)
out = {u: [round(float(x), 2), round(float(y), 2), round(float(r1), 1), round(float(r2), 1)]
       for u, x, y, r1, r2 in zip(d1.uid, p1, p2, d1.rain, d2.rain)}
made = dt.datetime.now().strftime('%H:%M on %d %B %Y').lstrip('0')
json.dump(dict(meta=dict(made=made, days=[str(d.date()) for d in days], model='Met Office forecast rain via Open-Meteo', dry_rain='Environment Agency rain gauges and Met Office radar', credit='Contains Met Office radar data, Crown copyright, CC BY-SA 4.0'), p=out, dry=dry),
          open('outlook.json', 'w'), separators=(',', ':'))
print(f"outlook: {len(out)} overflows, {int((p1 >= 0.5).sum())} at 50% or more tomorrow, made {made}")
