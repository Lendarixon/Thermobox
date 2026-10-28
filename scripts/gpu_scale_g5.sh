#!/bin/bash
cd /c/Users/ninja/Desktop/Thermobox
for N in 5000 20000; do
  export THERMOBOX_SMOKE_N=$N
  ./venv/Scripts/python.exe scripts/gpu_run.py 150 gpu/smoke_g5.py > logs/gpu_scale_g5_$N.log 2>&1
  echo "N=$N g5 rc=$?"
  sleep 6
done
echo G5DONE
