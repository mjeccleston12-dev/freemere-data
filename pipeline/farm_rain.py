"""Daily weather for Freemere's farm runoff and wind checks, from Open-Meteo (Met Office model).
1. Rain: average over the farmland corridor of each bathing water, yesterday, today and tomorrow (farm_cells.json).
   Waters with no farmland corridor (reservoirs, some spots) use the rain at the water itself.
2. Wind: for each coastal bathing water (coast.json: seaward bearing, lat, lon), the next 24 hours:
   hours with onshore wind (blowing from within 60 degrees of the seaward direction), strongest onshore wind (km/h),
   mean wind speed (km/h) and mean direction the wind blows from (degrees).
Writes farm.json {"meta":…, "r": {id: [y, t, tm]}, "w": {id: [onshore_hours, max_onshore, mean, dir]}}.
Usage: python3 farm_rain.py   (in the folder holding farm_cells.json and coast.json)"""
import json, sys, time, math, os, urllib.request, datetime as dt

def get(u):
    for k in range(4):
        try:
            r = json.load(urllib.request.urlopen(u, timeout=60))
            return r if isinstance(r, list) else [r]
        except Exception as e:
            if k == 3: sys.exit(f"Open-Meteo failed: {e}")
            time.sleep(10 * (k + 1))

def batches(cells, n=200):
    for i in range(0, len(cells), n): yield cells[i:i + n]

C = json.load(open('farm_cells.json'))            # {bw_id: [[lat, lon], ...]}
cells = sorted({(a, o) for v in C.values() for a, o in v})
rain = {}; days = None
for b in batches(cells):
    r = get("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(f"{a:.1f}" for a, _ in b) +
            "&longitude=" + ",".join(f"{o:.1f}" for _, o in b) +
            "&daily=precipitation_sum&past_days=1&forecast_days=2&models=ukmo_seamless&timezone=Europe/London")
    for c, x in zip(b, r):
        rain[c] = [v if v is not None else 0.0 for v in x['daily']['precipitation_sum']]
        days = x['daily']['time']
    time.sleep(0.5)
out = {}
for k, v in C.items():
    s = [rain[tuple(c)] for c in v if tuple(c) in rain]
    if s: out[k] = [round(sum(d[j] for d in s) / len(s), 1) for j in range(3)]

wind = {}
if os.path.exists('coast.json'):
    W = json.load(open('coast.json'))                 # {bw_id: [bearing, sea_fraction, lat, lon]}
    ids = sorted(W)
    for b in batches(ids):
        r = get("https://api.open-meteo.com/v1/forecast?latitude=" + ",".join(f"{W[i][2]:.3f}" for i in b) +
                "&longitude=" + ",".join(f"{W[i][3]:.3f}" for i in b) +
                "&hourly=wind_speed_10m,wind_direction_10m&forecast_hours=24&models=ukmo_seamless&timezone=Europe/London")
        for i, x in zip(b, r):
            sp = x['hourly']['wind_speed_10m']; di = x['hourly']['wind_direction_10m']
            pairs = [(s, d) for s, d in zip(sp, di) if s is not None and d is not None]
            if not pairs: continue
            on = [s for s, d in pairs if abs((d - W[i][0] + 180) % 360 - 180) <= 60]
            vx = sum(s * math.sin(math.radians(d)) for s, d in pairs); vy = sum(s * math.cos(math.radians(d)) for s, d in pairs)
            wind[i] = [len(on), round(max(on)) if on else 0, round(sum(s for s, _ in pairs) / len(pairs)),
                       round((math.degrees(math.atan2(vx, vy)) + 360) % 360)]
        time.sleep(0.5)

made = dt.datetime.now().strftime('%-H:%M on %-d %B %Y')
json.dump(dict(meta=dict(made=made, days=days, model='Met Office forecast via Open-Meteo'), r=out, w=wind),
          open('farm.json', 'w'), separators=(',', ':'))
wet = sum(1 for v in out.values() if max(v) >= 10)
onshore = sum(1 for v in wind.values() if v[0] >= 6 and v[1] >= 25)
print(f"farm: {len(out)} bathing waters, {len(cells)} rain cells, {wet} with 10 mm or more in a day; "
      f"wind: {len(wind)} coastal, {onshore} with strong onshore wind; made {made}")
