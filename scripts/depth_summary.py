"""Compact summaries of completed or explicitly partial depth evidence."""
import json
from pathlib import Path
import sys

for folder in sys.argv[1:]:
    for path in sorted(Path(folder).glob('seed*.json')):
        d = json.loads(path.read_text())
        s = d['samples'][-1]
        def total(flow, n):
            return sum(v for c,v in d['flows'][flow].items() if d['graphs'].get(c,{}).get('atoms',0)>=n)
        print('%s seed=%d ticks=%d asm=%d classes=%d alive=%d violence=%.3f%% drift=%.3g reactions/tick=%.3f holdings3=%d holdings7=%d' % (
            folder,d['seed'],d['ticks'],s['assembly_max'],s['n_compounds'],d['alive'],100*d['violence'],
            d['ledger']['mass_drift'],s['reactions']/d['ticks'],s['holdings']['agents_ge3'],s['holdings']['agents_ge7']))
        print('  ge3 consumed_units=%.4f emitted_units=%.4f live_spoil_units=%.4f reaction_input_events=%d produced_events=%d' % (
            total('consumed',3),total('emitted',3),total('spoil_live',3),total('reaction_inputs',3),total('produced',3)))
