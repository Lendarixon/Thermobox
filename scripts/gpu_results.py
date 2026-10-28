import json, glob, os
for f in sorted(glob.glob('gpu/verify_results/*.json')):
    d = json.load(open(f))
    keys = [k for k in d if k.startswith('inv') or k in ('ok', 'passed', 'checks')]
    print(os.path.basename(f), d.get('backend'), 'ms/tick', round(d.get('ms_tick', 0), 2), 'median', round(d.get('ms_tick_median', 0), 2),
          'alive', d.get('initial_alive'), '->', d.get('final_alive'), {k: d[k] for k in keys})
