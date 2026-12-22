"""Exit 1 if env.json looks empty (Environment Agency refused or failed), so the previous file is kept."""
import json, sys
d = json.load(open(sys.argv[1]))
n = len(d.get('risk', {}))
print('env check: risk forecasts', n)
sys.exit(0 if n >= 100 else 1)
