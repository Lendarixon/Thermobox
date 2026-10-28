#!/bin/bash
# serialized Vulkan smokes via gpu_run.py (lock, game check, timeout); stops at first failure
cd /c/Users/ninja/Desktop/Thermobox
for g in smoke_g5 smoke_g6; do
  echo "=== $g $(date +%H:%M:%S)"
  ./venv/Scripts/python.exe scripts/gpu_run.py 150 gpu/$g.py 2>&1 | tail -n 12
  rc=${PIPESTATUS[0]}
  echo "rc=$rc"
  if [ "$rc" != "0" ]; then echo "STOP at $g"; break; fi
  sleep 10
done
echo ALLDONE
