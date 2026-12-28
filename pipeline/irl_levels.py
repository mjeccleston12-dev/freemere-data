"""Collects the latest river and lake levels in the Republic of Ireland and writes irl_levels.json.
Source: waterlevel.ie, provided by the Office of Public Works (Creative Commons Attribution 4.0).
Keeps the last few hourly readings of each gauge, so that the site can say whether it is rising or falling.
Exits with an error, leaving the previous file alone, if the source looks wrong."""
import json, os, time, datetime as dt, urllib.request
OUT = os.path.join(os.environ.get('OUT', '.'), 'irl_levels.json')
URL = 'https://waterlevel.ie/geojson/latest/'
now = dt.datetime.now(dt.timezone.utc)
for i in range(3):
    try:
        F = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'Freemere (freemere.co.uk)'}), timeout=90))['features']; break
    except Exception as e:
        print('try', i + 1, repr(e)); time.sleep(10)
else: raise SystemExit('no answer')
try: old = {g[0]: g[4] for g in json.load(open(OUT))['g']}
except Exception: old = {}
P = lambda s: dt.datetime.strptime(s[:16], '%Y-%m-%dT%H:%M').replace(tzinfo=dt.timezone.utc)
G = []
for f in F:
    p = f['properties']
    if p.get('sensor_ref') != '0001' or p.get('err_code') not in (99, None): continue
    # waterlevel.ie allows only stations 00001 to 41000 to be republished without express permission
    if not str(p.get('station_ref', '')).isdigit() or not 1 <= int(p['station_ref']) <= 41000: continue
    try: v = float(p['value']); t = P(p['datetime'])
    except Exception: continue
    if not dt.timedelta(hours=-1) <= now - t <= dt.timedelta(hours=48): continue
    s = t.strftime('%Y-%m-%dT%H:%MZ')
    h = [x for x in old.get(p['station_ref'], []) if x[0] < s and now - P(x[0]) <= dt.timedelta(hours=7)] + [[s, round(v, 3)]]
    lon, lat = f['geometry']['coordinates'][:2]
    G.append([p['station_ref'], str(p['station_name'])[:60], round(lon, 4), round(lat, 4), h[-8:]])
if len(G) < 150: raise SystemExit('only %d gauges' % len(G))
json.dump({'at': now.strftime('%Y-%m-%dT%H:%MZ'), 'g': G}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(G), 'gauges')
