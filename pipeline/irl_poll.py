"""Collects current bathing notices for the Republic of Ireland and writes irl.json.
Sources (Environmental Protection Agency, Creative Commons Attribution 4.0):
  api.beaches.ie  - every tested beach and lake, with active notices and season-long restrictions
  data.epa.ie     - the official alerts feed, which covers identified bathing waters only; used as a cross-check
Exits with an error, leaving the previous irl.json alone, if the main source looks wrong."""
import json, os, re, sys, html, time, datetime as dt, urllib.request
OUT = os.environ.get('OUT', '.')
A = ('https://api.beaches.ie/odata/beaches?$top=1000&$expand=Incidents&$select=LocationId,Code,Name,CountyName,'
     'ClosedTypeName,RestrictionTypeName,HasRestrictionInPlace,Incidents')
B = 'https://data.epa.ie/bw/api/v1/alerts?per_page=500'

def get(u):
    for i in range(3):
        try:
            r = urllib.request.Request(u, headers={'User-Agent': 'Freemere (freemere.co.uk)', 'Accept': 'application/json'})
            return json.load(urllib.request.urlopen(r, timeout=60))
        except Exception as e:
            err = e; print('try', i + 1, u[:40], repr(e)); time.sleep(10)
    raise err

def tidy(s, n=160):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()[:n]

def kind(s):
    s = s.lower()
    if 'do not swim' in s or 'prohibit' in s: return 'no'
    if 'prior' in s: return 'prior'
    return 'adv'

def day(s): return str(s)[:10] if s else ''

def build(beaches, alerts):
    v = beaches['value']
    if len(v) < 200: raise SystemExit('only %d locations' % len(v))
    out, code = {}, {}
    for b in v:
        i = str(b['LocationId']); code[b['Code']] = i; L = []
        for x in b.get('Incidents') or []:
            if x.get('RestrictionTypeName') or x.get('IncidentDescription'):
                url = x.get('WarningNoticeUrl') or ''
                L.append({'k': kind(x.get('RestrictionTypeName') or ''), 'w': tidy(x.get('IncidentDescription') or x.get('NoticeTypeDesc')),
                          'g': tidy(x.get('RestrictionGroupTypeName')), 's': day(x.get('StartDate')), 'e': day(x.get('EndDate')),
                          'u': url if url.startswith('https://') else ''})
        if b.get('HasRestrictionInPlace') and not L:
            L.append({'k': kind(b.get('RestrictionTypeName') or ''), 'w': '', 'g': '', 's': '', 'e': '', 'u': '', 'all': 1})
        if L: out[i] = sorted(L, key=lambda n: ['no', 'adv', 'prior'].index(n['k']))
    extra = 0
    for a in (alerts or {}).get('list') or []:
        i = code.get(a.get('beach_id'))
        if i and i not in out:
            extra += 1
            out[i] = [{'k': kind(str(a.get('bathing_restriction_type') or '')), 'w': '', 'g': '', 's': day(a.get('start_date')), 'e': day(a.get('end_date')), 'u': ''}]
    print(len(v), 'locations,', len(out), 'with a notice,', extra, 'only in the alerts feed')
    return {'at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'ids': [b['LocationId'] for b in v], 'no': out}, v

if __name__ == '__main__':
    a = get(A)
    try: b = get(B)
    except Exception as e: print('::warning::alerts feed failed', e); b = None
    j, v = build(a, b)
    json.dump(j, open(os.path.join(OUT, 'irl.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    if os.environ.get('NAMES'):
        json.dump([[x['LocationId'], x['Name'], x['CountyName']] for x in v], open(os.environ['NAMES'], 'w'), ensure_ascii=False)
