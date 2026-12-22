"""env_merge.py NEW PREVIOUS: if the new env.json has no bathing water risk forecasts (the Environment Agency refused),
take the risk forecasts and heavy-rain list from the last good env.json, keeping the fresh river levels."""
import json, sys
new = json.load(open(sys.argv[1]))
try: old = json.load(open(sys.argv[2]))
except Exception: old = {}
if len(new.get('risk', {})) < 100 and len(old.get('risk', {})) >= 100:
    new['risk'], new['heavy'] = old['risk'], old.get('heavy', [])
    new['risk_from'] = old.get('at')
    json.dump(new, open(sys.argv[1], 'w'), separators=(',', ':'))
    print('env merge: risk forecasts from', old.get('at'), 'with fresh river levels', len(new.get('level', {})))
else:
    print('env merge: fresh risk forecasts', len(new.get('risk', {})))
