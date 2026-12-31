"""Confirms dry-weather spills against Environment Agency rain gauges (England).

The modelled daily rain in outlook.py can miss a band of real rain, as it did on Teesside on
29 December 2026, so an overflow is kept as a dry-weather spill only when measured rain agrees.
For each candidate overflow this looks at every EA tipping-bucket rain gauge within RADIUS_KM that
has reasonably complete readings, and keeps the flag only if at least one such gauge exists and
every one of them recorded under 1 mm in the 72 hours before the spill started (to an hour after)
and under 20 mm in the fortnight before that. With no usable gauge nearby the spill is not flagged,
because it cannot be confirmed. Uses only the standard library and pandas."""
import json, math, time, urllib.request, concurrent.futures as cf
import pandas as pd

API = 'https://environment.data.gov.uk/flood-monitoring'
RADIUS_KM = 10.0
WET_3D_MM = 1.0       # rain in the 72 hours before the spill that rules out a dry-weather spill
WET_14D_MM = 20.0     # rain in the fortnight before that (wet-winter groundwater spills)
MIN_COVER_3D = 0.9    # share of 15-minute readings a gauge needs in the 72-hour window
MIN_COVER_14D = 0.8   # and in the fortnight before


def _get(url, tries=4, timeout=60):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'freemere.co.uk dry-weather check'})
            return json.load(urllib.request.urlopen(req, timeout=timeout))
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(5 * (k + 1))


def _km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2 +
         math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def stations():
    """Every EA rain gauge with a 15-minute rainfall measure: list of (measure id, lat, lon, label)."""
    out = []
    for s in _get(API + '/id/stations?parameter=rainfall&_limit=10000')['items']:
        lat, lon = s.get('lat'), s.get('long')
        if isinstance(lat, list): lat = lat[0]
        if isinstance(lon, list): lon = lon[0]
        if lat is None or lon is None:
            continue
        ms = s.get('measures') or []
        if isinstance(ms, dict): ms = [ms]
        for m in ms:
            mid = m.get('@id', '') if isinstance(m, dict) else str(m)
            if 'rainfall' in mid and '15_min' in mid:
                out.append((mid, float(lat), float(lon), s.get('label') or s.get('notation', '')))
                break
    return out


def _readings(mid, start, end):
    u = (mid + '/readings?startdate=' + start.strftime('%Y-%m-%d') + '&enddate=' + end.strftime('%Y-%m-%d') +
         '&_sorted&_limit=10000')
    it = _get(u.replace("http://", "https://", 1))["items"]
    if not it:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    d = pd.DataFrame(it)
    t = pd.to_datetime(d.dateTime, utc=True).dt.tz_localize(None)
    s = pd.Series(pd.to_numeric(d.value, errors='coerce').values, index=t)
    s = s[~s.index.duplicated()].sort_index()
    return s[(s >= 0) & (s < 100)]   # drops faulty readings (negative or impossible 15-minute totals)


def _window(s, a, b, cover):
    w = s[(s.index > a) & (s.index <= b)]
    need = (b - a) / pd.Timedelta(minutes=15)
    return float(w.sum()) if len(w) >= cover * need else None


def confirm(cands, log=print):
    """cands: {uid: (lat, lon, start 'YYYY-MM-DD HH:MM' UTC)}. Returns {uid: (rain_3d, rain_14d, n_gauges,
    nearest_km)} for spills that the gauges confirm as dry; the rest are left out. Raises if the station
    list cannot be read, so the caller can publish no flags rather than unconfirmed ones."""
    if not cands:
        return {}
    G = stations()
    near = {}
    for u, (lat, lon, st) in cands.items():
        near[u] = sorted((_km(lat, lon, g[1], g[2]), g[0]) for g in G if abs(g[1] - lat) < 0.2 and abs(g[2] - lon) < 0.3)
        near[u] = [(round(k, 1), m) for k, m in near[u] if k <= RADIUS_KM]
    t0 = min(pd.Timestamp(st) for _, _, st in cands.values()) - pd.Timedelta(days=17)
    t1 = pd.Timestamp.utcnow().tz_localize(None) + pd.Timedelta(days=1)
    need = sorted({m for v in near.values() for _, m in v})
    data, failed = {}, 0
    with cf.ThreadPoolExecutor(8) as ex:
        fut = {ex.submit(_readings, m, t0, t1): m for m in need}
        for f in cf.as_completed(fut):
            try: data[fut[f]] = f.result()
            except Exception: failed += 1
    log(f"dry gauges: {len(G)} EA rain gauges, {len(need)} within {RADIUS_KM:g} km of {len(cands)} candidates, {failed} unreadable")
    ok = {}
    for u, (lat, lon, st) in cands.items():
        t = pd.Timestamp(st)
        r3s, r14s, kms = [], [], []
        for km, m in near[u]:
            s = data.get(m)
            if s is None or s.empty: continue
            r3 = _window(s, t - pd.Timedelta(hours=72), t + pd.Timedelta(hours=1), MIN_COVER_3D)
            r14 = _window(s, t - pd.Timedelta(days=16), t - pd.Timedelta(hours=72), MIN_COVER_14D)
            if r3 is None or r14 is None: continue
            r3s.append(r3); r14s.append(r14); kms.append(km)
        if not r3s:
            why = 'no usable gauge within %g km' % RADIUS_KM
        elif max(r3s) >= WET_3D_MM:
            why = f'{max(r3s):.1f} mm measured in the 72 hours before'
        elif max(r14s) >= WET_14D_MM:
            why = f'{max(r14s):.1f} mm measured in the fortnight before'
        else:
            ok[u] = (round(max(r3s), 1), round(max(r14s), 1), len(r3s), min(kms))
            why = f'confirmed dry by {len(r3s)} gauge(s), {max(r3s):.1f} mm in 72 hours'
        log(f"dry gauges: {u} {st} {why}")
    return ok
