#!/bin/bash
# CPU reference then Vulkan smoke at several population sizes, serialized through gpu_run.py
cd /c/Users/ninja/Desktop/Thermobox
for N in 5000 20000; do
  export THERMOBOX_SMOKE_N=$N
  for g in g1 g2 g3 g4 g5; do
    PYTHONPATH=$PWD NUMBA_CACHE_DIR=$PWD/.numba_cache timeout 600 ./venv/Scripts/python.exe gpu/smoke_$g.py > /dev/null 2>&1
    ./venv/Scripts/python.exe scripts/gpu_run.py 150 gpu/smoke_$g.py > logs/gpu_scale_${g}_$N.log 2>&1
    echo "N=$N $g rc=$?"
    sleep 6
  done
done
echo SCALEDONE
