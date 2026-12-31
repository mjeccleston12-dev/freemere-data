"""Confirms dry-weather spills against Environment Agency rain gauges (England).

The modelled daily rain in outlook.py can miss a band of real rain, as it did on Teesside on
29 December 2026, so an overflow is kept as a dry-weather spill only when measured rain agrees.
For each candidate overflow this looks at every EA rain gauge within RADIUS_KM that has reasonably
complete readings: all gauges in the real-time flood-monitoring API (15-minute, or hourly where that is
all a gauge reports), plus any extra 15-minute or hourly gauges in the EA Hydrology API, and keeps the flag only if at least one such gauge exists and
every one of them recorded under 1 mm in the 72 hours before the spill started (to an hour after)
and under 20 mm in the fortnight before that. With no usable gauge nearby the spill is not flagged,
because it cannot be confirmed. Uses only the standard library and pandas."""
import json, math, time, urllib.request, concurrent.futures as cf
import pandas as pd

API = 'https://environment.data.gov.uk/flood-monitoring'
HYDRO = 'https://environment.data.gov.uk/hydrology'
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


def _num(v):
    return v[0] if isinstance(v, list) else v


def stations():
    """Every EA rain gauge with a location in the real-time flood-monitoring API, at 15-minute or hourly
    resolution (15-minute preferred): list of (measure id, lat, lon, minutes, source)."""
    out = []
    for s in _get(API + '/id/stations?parameter=rainfall&_limit=10000')['items']:
        lat, lon = _num(s.get('lat')), _num(s.get('long'))
        if lat is None or lon is None:
            continue
        ms = s.get('measures') or []
        if isinstance(ms, dict): ms = [ms]
        ids = [m.get('@id', '') if isinstance(m, dict) else str(m) for m in ms]
        ids = [i for i in ids if 'rainfall' in i and i.endswith('-mm')]
        best = [i for i in ids if '15_min' in i] or [i for i in ids if '1_h' in i]
        if best:
            out.append((best[0], float(lat), float(lon), 15 if '15_min' in best[0] else 60, 'fm'))
    return out


def hydrology_stations(known):
    """Extra gauges from the EA Hydrology API (15-minute or hourly rainfall) that are not already in the
    flood-monitoring list (none within 0.3 km). Optional: returns [] if the API cannot be read."""
    out = []
    try:
        items = _get(HYDRO + '/id/stations?observedProperty=rainfall&status.label=Active&_limit=5000', tries=2)['items']
    except Exception:
        return out
    for s in items:
        lat, lon = _num(s.get('lat')), _num(s.get('long'))
        if lat is None or lon is None:
            continue
        lat, lon = float(lat), float(lon)
        if any(abs(g[1] - lat) < 0.01 and _km(lat, lon, g[1], g[2]) < 0.3 for g in known):
            continue
        ms = s.get('measures') or []
        if isinstance(ms, dict): ms = [ms]
        for per in (900, 3600):
            m = [x for x in ms if isinstance(x, dict) and _num(x.get('period')) == per and 'rainfall' in str(x.get('parameter', x.get('@id', '')))]
            if m:
                out.append((m[0]['@id'], lat, lon, per // 60, 'hy')); break
    return out


def _readings(g, start, end):
    mid, src = g[0].replace('http://', 'https://', 1), g[4]
    if src == 'fm':
        u = mid + '/readings?startdate=' + start.strftime('%Y-%m-%d') + '&enddate=' + end.strftime('%Y-%m-%d') + '&_sorted&_limit=10000'
    else:
        u = mid + '/readings?mineq-date=' + start.strftime('%Y-%m-%d') + '&maxeq-date=' + end.strftime('%Y-%m-%d') + '&_limit=10000'
    it = _get(u)['items']
    if not it:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    d = pd.DataFrame(it)
    t = pd.to_datetime(d.dateTime, utc=True).dt.tz_localize(None)
    s = pd.Series(pd.to_numeric(d.value, errors='coerce').values, index=t).dropna()
    s = s[~s.index.duplicated()].sort_index()
    return s[(s >= 0) & (s < 100)]   # drops faulty readings (negative or impossible totals)


def _window(s, a, b, cover, minutes):
    w = s[(s.index > a) & (s.index <= b)]
    need = (b - a) / pd.Timedelta(minutes=minutes)
    return float(w.sum()) if len(w) >= cover * need else None


def confirm(cands, log=print):
    """cands: {uid: (lat, lon, start 'YYYY-MM-DD HH:MM' UTC)}. Returns {uid: (rain_3d, rain_14d, n_gauges,
    nearest_km, radar_3d, radar_14d)} for spills that the gauges and the Met Office radar confirm as dry; the rest are left out. Raises if the station
    list cannot be read, so the caller can publish no flags rather than unconfirmed ones."""
    if not cands:
        return {}
    G = stations()
    n_fm = len(G)
    G += hydrology_stations(G)
    byid = {g[0]: g for g in G}
    near = {}
    for u, (lat, lon, st) in cands.items():
        near[u] = sorted((_km(lat, lon, g[1], g[2]), g[0]) for g in G if abs(g[1] - lat) < 0.2 and abs(g[2] - lon) < 0.3)
        near[u] = [(round(k, 1), m) for k, m in near[u] if k <= RADIUS_KM]
    t0 = min(pd.Timestamp(st) for _, _, st in cands.values()) - pd.Timedelta(days=17)
    t1 = pd.Timestamp.utcnow().tz_localize(None) + pd.Timedelta(days=1)
    need = sorted({m for v in near.values() for _, m in v})
    data, failed = {}, 0
    with cf.ThreadPoolExecutor(8) as ex:
        fut = {ex.submit(_readings, byid[m], t0, t1): m for m in need}
        for f in cf.as_completed(fut):
            try: data[fut[f]] = f.result()
            except Exception: failed += 1
    log(f"dry gauges: {n_fm} EA flood-monitoring and {len(G) - n_fm} extra EA Hydrology rain gauges, {len(need)} within {RADIUS_KM:g} km of {len(cands)} candidates, {failed} unreadable")
    # Met Office radar for the same windows: 15-minute images for the 72 hours, hourly for the fortnight
    try:
        import radar
        win = {u: [(pd.Timestamp(st) - pd.Timedelta(hours=72), pd.Timestamp(st) + pd.Timedelta(hours=1), 15),
                   (pd.Timestamp(st) - pd.Timedelta(days=16), pd.Timestamp(st) - pd.Timedelta(hours=72), 60)]
               for u, (lat, lon, st) in cands.items()}
        RAD = radar.rain({u: (lat, lon) for u, (lat, lon, st) in cands.items()}, win, log=log)
    except Exception as e:
        log(f"radar: failed ({e}), using rain gauges only"); RAD = {}
    ok = {}
    for u, (lat, lon, st) in cands.items():
        t = pd.Timestamp(st)
        r3s, r14s, kms = [], [], []
        for km, m in near[u]:
            s = data.get(m)
            if s is None or s.empty: continue
            mn = byid[m][3]
            r3 = _window(s, t - pd.Timedelta(hours=72), t + pd.Timedelta(hours=1), MIN_COVER_3D, mn)
            r14 = _window(s, t - pd.Timedelta(days=16), t - pd.Timedelta(hours=72), MIN_COVER_14D, mn)
            if r3 is None or r14 is None: continue
            r3s.append(r3); r14s.append(r14); kms.append(km)
        rr3, rr14 = (RAD.get(u) or [None, None])
        a3 = r3s + ([rr3] if rr3 is not None else []); a14 = r14s + ([rr14] if rr14 is not None else [])
        src = f"{len(r3s)} gauge(s), radar {rr3 if rr3 is not None else 'n/a'} mm"
        if not r3s and rr3 is None:
            why = f'no usable gauge within {RADIUS_KM:g} km and no radar'
        elif max(a3) >= WET_3D_MM:
            why = f'{max(a3):.1f} mm in the 72 hours before ({src})'
        elif a14 and max(a14) >= WET_14D_MM:
            why = f'{max(a14):.1f} mm in the fortnight before ({src})'
        else:
            ok[u] = (round(max(a3), 1), round(max(a14), 1) if a14 else None, len(r3s), min(kms) if kms else None,
                     rr3, rr14)
            why = f'confirmed dry: {max(a3):.1f} mm in 72 hours ({src})'
        log(f"dry gauges: {u} {st} {why}")
    return ok
