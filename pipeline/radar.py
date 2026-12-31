"""Met Office UK radar rainfall at overflow positions, for the dry-weather check.

Reads the Met Office "UK Composite, Surface Rain Rate Estimate" (1 km, every 15 minutes, ODIM HDF5) from
the free AWS Open Data bucket met-office-radar-obs-data (no account or key). Each file gives a rain rate
in mm/h; a 15-minute file is counted as 0.25 hours of rain. For each point the rain over a window is the total in the
wettest 1 km cell within RADIUS_KM, so a shower just beside the overflow still counts.

Contains Met Office radar data, British Crown copyright, licensed under CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/). Needs h5py, numpy and pyproj."""
import io, time, urllib.request, concurrent.futures as cf
import numpy as np, pandas as pd

BUCKET = 'https://met-office-radar-obs-data.s3.eu-west-2.amazonaws.com/radar/'
NAME = '%Y/%m/%d/%Y%m%d%H%M_ODIM_ng_radar_rainrate_composite_1km_UK.h5'
RADIUS_KM = 2.0
CREDIT = 'Contains Met Office radar data, Crown copyright, CC BY-SA 4.0'


def _get(t, tries=3):
    u = BUCKET + t.strftime(NAME)
    for k in range(tries):
        try:
            return urllib.request.urlopen(u, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): return None   # no file for that time (gaps happen in maintenance)
            if k == tries - 1: raise
        except Exception:
            if k == tries - 1: raise
        time.sleep(3 * (k + 1))


def _attrs(g):
    return {k: (v.decode() if isinstance(v, bytes) else v.item() if hasattr(v, 'item') and np.ndim(v) == 0 else v)
            for k, v in g.attrs.items()}


class Grid:
    """Pixel lookup built from the first file's /where (or /dataset1/where) attributes."""
    def __init__(self, f, log):
        import pyproj
        w = _attrs(f['where']) if 'where' in f else {}
        if 'projdef' not in w and 'dataset1/where' in f: w.update(_attrs(f['dataset1/where']))
        self.proj = pyproj.Proj(w['projdef'])
        self.nx, self.ny = int(w['xsize']), int(w['ysize'])
        self.dx, self.dy = float(w['xscale']), float(w['yscale'])
        self.x0, self.y0 = self.proj(float(w['UL_lon']), float(w['UL_lat']))   # top-left corner
        xr, yl = self.proj(float(w['LR_lon']), float(w['LR_lat']))
        log(f"radar: grid {self.nx} x {self.ny}, {self.dx:g} x {self.dy:g} m, projdef {w['projdef']}, "
            f"corner check {round((xr - self.x0) / self.dx)} x {round((self.y0 - yl) / self.dy)} cells")

    def cells(self, lat, lon, km):
        x, y = self.proj(lon, lat)
        c, r = (x - self.x0) / self.dx, (self.y0 - y) / self.dy
        n = int(np.ceil(km * 1000 / min(self.dx, self.dy)))
        out = [(int(r + i), int(c + j)) for i in range(-n, n + 1) for j in range(-n, n + 1)
               if (i * self.dy) ** 2 + (j * self.dx) ** 2 <= (km * 1000) ** 2]
        return [(a, b) for a, b in out if 0 <= a < self.ny and 0 <= b < self.nx]


def _read(raw):
    import h5py
    f = h5py.File(io.BytesIO(raw), 'r')
    d = f['dataset1/data1']
    w = _attrs(d['what']) if 'what' in d else {}
    if 'gain' not in w and 'dataset1/what' in f: w = {**_attrs(f['dataset1/what']), **w}
    a = d['data'][()].astype(float)
    nod, und = w.get('nodata'), w.get('undetect')
    v = a * float(w.get('gain', 1.0)) + float(w.get('offset', 0.0))
    if und is not None: v[a == und] = 0.0
    if nod is not None: v[a == nod] = np.nan
    v[(v < 0) | (v > 500)] = np.nan
    return f, w, v


def rain(points, windows, log=print, budget_s=420):
    """points: {key: (lat, lon)}; windows: {key: [(start, end, step_minutes), ...]} in UTC.
    Returns {key: [mm or None per window]}: the rain in each window at the wettest cell near the point,
    or None where under 90% of the images could be read. Gives up (all None) after budget_s seconds."""
    times = sorted({t for ws in windows.values() for a, b, m in ws
                    for t in pd.date_range(a.ceil('15min'), b, freq=f'{m}min')})
    t0, imgs, grid, cells, missing = time.time(), {}, None, {}, 0

    _get(times[0], tries=1)   # quick probe: raises at once if the bucket cannot be reached
    ex = cf.ThreadPoolExecutor(16)
    futs = {ex.submit(_get, t): t for t in times}
    try:
        for fu in cf.as_completed(futs, timeout=budget_s):
            t = futs[fu]
            try: raw = fu.result()
            except Exception: raw = None
            if raw is None: missing += 1; continue
            try:
                f, w, v = _read(raw)
            except Exception:
                missing += 1; continue
            if grid is None:
                log(f"radar: first image {t}, quantity {w.get('quantity')}, gain {w.get('gain')}, offset {w.get('offset')}, "
                    f"nodata {w.get('nodata')}, undetect {w.get('undetect')}, shape {v.shape}")
                grid = Grid(f, log)
                cells = {k: grid.cells(lat, lon, RADIUS_KM) for k, (lat, lon) in points.items()}
            imgs[t] = {k: np.array([v[r, cc] for r, cc in c] or [np.nan]) for k, c in cells.items()}
    except cf.TimeoutError:
        log(f"radar: stopped after {budget_s} s with {len(imgs)} of {len(times)} images")
        ex.shutdown(wait=False, cancel_futures=True)
        return {k: [None] * len(w) for k, w in windows.items()}
    ex.shutdown(wait=False, cancel_futures=True)
    log(f"radar: {len(imgs)} of {len(times)} images read in {round(time.time() - t0)} s, {missing} missing")
    out = {}
    for k, ws in windows.items():
        res = []
        for a, b, m in ws:
            ts = list(pd.date_range(a.ceil('15min'), b, freq=f'{m}min'))
            got = [imgs[t][k] for t in ts if t in imgs and np.isfinite(imgs[t][k]).any()]
            if not ts or len(got) < 0.9 * len(ts): res.append(None); continue
            tot = np.nansum(np.vstack(got), axis=0) * m / 60     # rain in each nearby cell over the window
            res.append(round(float(tot.max()), 1))                # the wettest cell
        out[k] = res
    return out
