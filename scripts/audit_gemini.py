import json, collections, re, glob, os
rows = []
for _l in open(r'C:\Users\ninja\.claude\skills\emode\usage.jsonl', encoding='utf-8', errors='replace'):
    try:
        rows.append(json.loads(_l))
    except Exception:
        pass
today = [r for r in rows if r['t'] >= '2026-10-28 01:00' and 'gemini' in (r.get('spec', '') + r.get('model', '')).lower() or (r['t'] >= '2026-10-28 01:00' and r.get('spec', '').startswith('agy'))]
def tok(r):
    t = r.get('tok') or ''
    m = re.match(r'(\d+)/(\d+)', t)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
tin = sum(tok(r)[0] for r in today); tout = sum(tok(r)[1] for r in today)
ok = sum(1 for r in today if r['ok'])
print('emode gemini calls today:', len(today), 'ok', ok, 'failed', len(today) - ok, 'in_tok', tin, 'out_tok', tout)
fail_t = sum(r['sec'] for r in today if not r['ok'])
print('wall seconds in failed calls:', fail_t, ' in ok calls:', sum(r['sec'] for r in today if r['ok']))
errs = collections.Counter((r.get('err') or '')[:60] for r in today if not r['ok'])
print('failure reasons:', errs.most_common(6))
hours = collections.Counter(r['t'][11:13] for r in today)
print('calls per hour:', sorted(hours.items()))
big = sorted(today, key=lambda r: -tok(r)[0])[:5]
print('largest by input tokens:', [(r['t'][11:16], tok(r)) for r in big])
# agy direct logs
logs = glob.glob(r'C:\Users\ninja\Desktop\Thermobox\logs\agy_*.log')
print('agy direct jobs:', len(logs), ' total log bytes:', sum(os.path.getsize(p) for p in logs))
waits = 0
for p in logs:
    t = open(p, encoding='utf-8', errors='replace').read().lower()
    waits += t.count('i will wait') + t.count('waiting for') + t.count('waiting.')
print('wait-loop messages in agy logs (each = a model turn):', waits)
