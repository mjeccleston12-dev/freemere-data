"""Collects confirmed blue-green algae reports and writes algae.json. The sources update weekly at most, so it
does nothing if the published file is under 20 hours old (set FORCE=1 to collect anyway).
Source ni: Department of Agriculture, Environment and Rural Affairs, Northern Ireland, Open Government Licence v3.0.
Each report is [source, date, latitude, longitude, place]. Only the last 365 days are kept.
Exits with an error, leaving the previous file alone, if a source looks wrong."""
import json, os, time, datetime as dt, urllib.request
OUT = os.path.join(os.environ.get('OUT', '.'), 'algae.json')
NI = ('https://services-eu1.arcgis.com/kswen6BYexuc1SUk/arcgis/rest/services/BGA_Confirmed_Locations_PublicView/'
      'FeatureServer/0/query?where=1%3D1&outFields=SiteName,DateLatestConfirmedReport&outSR=4326'
      '&orderByFields=OBJECTID&resultRecordCount=1000&f=json&resultOffset=')
now = dt.datetime.now(dt.timezone.utc)
try:
    old = json.load(open(OUT))
    if not os.environ.get('FORCE') and now - dt.datetime.strptime(old['at'], '%Y-%m-%dT%H:%MZ').replace(tzinfo=dt.timezone.utc) < dt.timedelta(hours=20):
        print('collected recently'); raise SystemExit(0)
except (OSError, ValueError, KeyError): pass

def get(u):
    for i in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Freemere (freemere.co.uk)'}), timeout=60))
        except Exception as e: err = e; print('try', i + 1, repr(e)); time.sleep(10)
    raise err

F = []
while True:
    j = get(NI + str(len(F)))
    if 'features' not in j: raise SystemExit('unexpected answer: ' + str(j)[:200])
    F += j['features']
    if not j.get('exceededTransferLimit') or not j['features']: break
if len(F) < 300: raise SystemExit('only %d reports' % len(F))
R = set()
for f in F:
    a, g = f['attributes'], f.get('geometry') or {}
    if not a.get('DateLatestConfirmedReport') or g.get('x') is None: continue
    d = dt.datetime.fromtimestamp(a['DateLatestConfirmedReport'] / 1000, dt.timezone.utc)
    if not dt.timedelta(days=-1) <= now - d <= dt.timedelta(days=365) or not (53.9 < g['y'] < 55.5 and -8.3 < g['x'] < -5.2): continue
    R.add(('ni', d.strftime('%Y-%m-%d'), round(g['y'], 4), round(g['x'], 4), ' '.join(str(a.get('SiteName') or '').split())[:60]))
json.dump({'at': now.strftime('%Y-%m-%dT%H:%MZ'), 'r': sorted(R, key=lambda r: r[1], reverse=True)}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(F), 'reports,', len(R), 'in the last year')
