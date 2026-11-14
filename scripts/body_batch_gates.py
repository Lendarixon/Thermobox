"""Run unchanged acceptance commands, preserving complete stdout and exit codes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('phase', choices=['before', 'after'])
    p.add_argument('--batch', choices=['on', 'off'], default='off')
    a = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.environ['PYTHONPATH'] = str(root) + os.pathsep + os.environ.get('PYTHONPATH', '')
    out = root / 'reports' / 'body_batch' / a.phase
    out.mkdir(parents=True, exist_ok=True)
    # Keep temporary save/load artifacts and all caches within this worktree.
    tmp = root / 'reports' / 'body_batch' / 'tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ.update(TMP=str(tmp), TEMP=str(tmp), PYTHONDONTWRITEBYTECODE='1',
                      NUMBA_CACHE_DIR=str(root / 'reports' / 'body_batch' / 'numba_cache'),
                      PYTHONIOENCODING='utf-8', NUMBA_NUM_THREADS='16',
                      PYTEST_ADDOPTS='--basetemp=' + (out / 'pytest_tmp').as_posix())
    os.environ['THERMOBOX_BODY_BATCH'] = '1' if a.batch == 'on' else '0'
    os.environ['TI_OFFLINE_CACHE_FILE_PATH'] = str(root / 'reports' / 'body_batch' / 'taichi_cache')
    commands = [
        ('world', ['scripts/world_hash.py']),
        ('energy', ['scripts/energy_hash.py']),
        ('energy_formation', ['scripts/energy_hash.py', '--thermo', 'formation']),
        ('fast', ['scripts/accept.py', 'fast']),
        ('fast_supported', ['scripts/accept.py', '--level', 'fast', '--tag', 'body_batch_' + a.phase]),
        ('pytest', ['-m', 'pytest', 'tests/', '-q', '-x']),
        ('play', ['scripts/play_accept.py', '--seeds', '1,2', '--ticks', '500', '--jobs', '2', '--no-ui', '--tag', 'body_batch_' + a.phase]),
        ('bench', ['scripts/body_batch_bench.py']),
    ]
    codes = {}
    for name, cmd in commands:
        print('START', name, flush=True)
        with (out / (name + '.log')).open('w', encoding='utf-8') as f:
            code = subprocess.call([sys.executable, '-B'] + cmd, cwd=root, stdout=f, stderr=subprocess.STDOUT)
        codes[name] = code
        (out / 'exit_codes.json').write_text(json.dumps(codes, indent=2))
        print('DONE', name, code, flush=True)
