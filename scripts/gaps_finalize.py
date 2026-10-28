"""Verify frozen acceptance artifacts and emit an ASCII summary."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
report = ROOT / 'reports'
data = json.loads((report / 'gaps_after/summary.json').read_text())
manifest = json.loads((report / 'gaps_after/source_sha256.json').read_text())
changed = [n for n, h in manifest.items()
           if hashlib.sha256((ROOT / 'thermobox' / n).read_bytes()).hexdigest() != h]
assert not changed, changed

# PowerShell redirection from early runs used UTF-16. Preserve all text, escaping
# non-ASCII diagnostics rather than discarding the original failed-run evidence.
for path in report.glob('gaps*.log'):
    raw = path.read_bytes()
    text = raw.decode('utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig')
    path.write_bytes(text.encode('ascii', errors='backslashreplace'))

test_text = (report / 'gaps_tests_final.log').read_text(encoding='ascii')
match = re.search(r'(\d+) passed, (\d+) xfailed', test_text)
assert match and int(match[2]) == 1 and not re.search(r'\d+ failed', test_text)
result = dict(speed_before=json.loads((report / 'gaps_before/scale_20000.json').read_text())['tps'],
              speed_after=data['scale_20000']['tps'], tests=match[0],
              measured_core_hashes_match=True, seeds={})
assert result['speed_after'] >= 5
for seed in (1, 2, 3):
    name = 'seed%d_3000' % seed
    after = data[name]
    before = json.loads((report / 'gaps_first_after' / (name + '.json')).read_text())
    fields = ('alive', 'minimum', 'ledger', 'actions', 'latest')
    assert all(after[k] == before[k] for k in fields), name
    assert after['alive'] >= 300
    ledger = after['ledger']
    relative_energy = abs(ledger['energy_balance_err']) / ledger['energy_in']
    assert abs(ledger['mass_drift']) < 1e-3 and relative_energy < 1e-6
    result['seeds'][seed] = dict(alive=after['alive'], minimum=after['minimum'],
        folded=after['folded_primitives'], invest_actions=after['actions'][8],
        mass_drift_relative=ledger['mass_drift'], energy_error=ledger['energy_balance_err'],
        energy_error_relative=relative_energy, performance_edits_exact=True)
(report / 'gaps_acceptance.json').write_text(json.dumps(result, indent=2), encoding='ascii')
print(json.dumps(result, indent=2))
