#!/bin/bash
cd /c/Users/ninja/Desktop/Thermobox
for g in g1 g2 g3 g4 g5 g6; do
  echo "=== cpu $g $(date +%H:%M:%S)"
  PYTHONPATH=$PWD NUMBA_CACHE_DIR=$PWD/.numba_cache PYTHONIOENCODING=utf-8 timeout 900 ./venv/Scripts/python.exe gpu/smoke_$g.py 2>&1 | tail -n 4
done
echo CPUDONE
