"""Compare untouched behavior fields and interpret the completed seed reports."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
from thermobox.sim import Sim


results = {}
for seed in (7, 8):
    out = ROOT / 'reports' / ('polish_seed%d' % seed)
    summary = json.loads((out / 'summary.json').read_text())
    assert summary['ticks'] == 5000
    old = list(csv.DictReader((ROOT / 'reports' / ('chk_s%d' % seed) / 'metrics.csv').open()))
    new = list(csv.DictReader((out / 'metrics.csv').open()))
    same = (len(old) == len(new) and all(
        all(a[k] == b[k] for k in a if k != 'price_cv_cells') for a, b in zip(old, new)))
    assert same, 'physical/old-audit time series changed for seed %d' % seed
    sim = Sim.load(out / 'endpoint.npz')
    sizes = np.array([len(sim.chem.graph(c)[0]) for c in range(sim.chem.n_compounds)])
    a = sim.a
    ids = a['inv_cid'][a['alive']]
    qty = a['inv_qty'][a['alive']]
    held = {}
    for threshold in (3, 7):
        mask = (ids >= 0) & (qty >= .05) & (sizes[np.maximum(0, ids)] >= threshold)
        waste = ((sim.eco.waste_cid >= 0) & (sim.eco.waste_qty >= .05)
                 & (sizes[np.maximum(0, sim.eco.waste_cid)] >= threshold))
        held[str(threshold)] = dict(agents_holding=int(mask.any(axis=1).sum()),
                                   inventory_units=float(qty[mask].sum(dtype=np.float64)),
                                   waste_cells=int(waste.any(axis=1).sum()),
                                   waste_units=float(sim.eco.waste_qty[waste].sum(dtype=np.float64)))
    d = json.loads((out / 'chemistry_diagnostics.json').read_text())
    results[str(seed)] = dict(behavior_rows_equal_except_price_cv=same, samples=len(new),
                             positive_cv_samples=sum(float(r['price_cv_cells']) > 0 for r in new),
                             live_agents=int(a['alive'].sum()), endpoint_material_at_least_atoms=held,
                             growth_feasibility=d['sampled_growth_feasibility'])
    row = summary['latest']
    role = row['most_traded_good_role']
    lines = ['\n## Interpretation\n',
             'Leader: %s. Actual direct consumption: %s (%.6f units).' %
             (row['most_traded_good'], row['most_traded_good_consumed_directly'], row['most_traded_good_consumed_units']),
             'This leader is %s. Receipt-then-resale concentration does not establish stable Menger-style money.' %
             ('the staple food' if role == 'staple food' else 'a raw ingredient with zero consumption exergy' if role == 'element' else 'a compound'),
             'Resold units (all goods): %.6f; historical share: %.6f; active-bin leadership: %.6f over %d bins.' %
             (row['retraded_volume_cumulative'], row['most_traded_share'], row['marketable_good_stability'], row['marketable_good_windows']),
             'Assembly is a reusable-fragment approximation, not atom count. No size ceiling is configured in Sim.',
             'Synthetic endpoint contacts admit %d larger-product candidates, %d within 4 energy and %d within 55 energy per full unit.' %
             tuple(d['sampled_growth_feasibility'][k] for k in ('larger_candidates', 'within_4_sunlight_full_unit', 'within_55_agent_energy_full_unit')),
             'These probes establish physical feasibility, not endogenous availability, utility or profit. No flows or rules changed.',
             'At endpoint, %d/%d living agents hold >=7-atom material above the 0.05-unit encounter threshold; it occurs in %d/%d waste cells.' %
             (held['7']['agents_holding'], int(a['alive'].sum()), held['7']['waste_cells'], sim.eco.n_cells),
             'All %d original sampled rows reproduce the independent check for every original field except the repaired price_cv_cells.' % len(new),
             'See chemistry_diagnostics.json and endpoint.npz for the exact endpoint evidence.', '']
    report = out / 'report.md'
    report.write_text(report.read_text(encoding='ascii').split('\n## Interpretation\n')[0]
                      + '\n'.join(lines), encoding='ascii')

files = ['thermobox/metrics.py', 'thermobox/sim.py', 'tests/test_polish_metrics.py',
         'tests/test_player_story.py', 'tests/test_ui.py', 'README_PLAY.md',
         'scripts/polish_check.py', 'scripts/polish_ui_bench.py', 'scripts/polish_finalize.py']
results['source_sha256'] = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files}
(ROOT / 'reports' / 'polish_validation.json').write_text(json.dumps(results, indent=2), encoding='ascii')
print(json.dumps({k: v for k, v in results.items() if k != 'source_sha256'}, indent=2))
