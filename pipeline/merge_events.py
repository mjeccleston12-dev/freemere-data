"""Reconstructs spills from the raw event log (events.csv).
Water companies often send several "started" alerts for one spill, and a spill first seen as an open
status alert is often recorded again, with its end, as the latest event. Raw rows therefore overlap or
are left open. This merges them per overflow:
  - a row that starts before the current spill has ended is the same spill (the spill is extended);
  - an open row followed by another start within 48 hours is the same continuing spill;
  - an open row followed by a start more than 48 hours later ended at an unknown time, so it is given
    2 hours (the site's existing assumption for a spill whose end was not seen).
The last row for an overflow may stay open; the site treats it as ongoing only while the live status says spilling."""
import pandas as pd
GAP=pd.Timedelta(hours=48); DEF=pd.Timedelta(hours=2)
def merge(E):
    out=[]
    for uid,g in E.sort_values(['id','s']).groupby('id',sort=False):
        cur=None
        for r in g.itertuples():
            s,e=r.s,(r.e if pd.notna(r.e) else None)
            if cur is None: cur=[s,e,r.co]; continue
            cs,ce,_=cur
            if ce is None:
                if s-cs<=GAP:  # continuing spill
                    cur[1]=e; continue
                out.append((uid,cs,cs+DEF,cur[2])); cur=[s,e,r.co]; continue
            if s<=ce:  # overlaps the current spill
                if e is None: cur[1]=None
                elif e>ce: cur[1]=e
                continue
            out.append((uid,cs,ce,cur[2])); cur=[s,e,r.co]
        if cur: out.append((uid,cur[0],cur[1],cur[2]))
    M=pd.DataFrame(out,columns=['id','s','e','co'])
    return M
