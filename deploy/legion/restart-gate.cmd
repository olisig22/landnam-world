@echo off
rem Restarts only the gate (the tunnel keeps running). The world waits meanwhile and loses no turns.
taskkill /FI "WINDOWTITLE eq landnam-gate*" /F >nul 2>&1
timeout /t 2 >nul
start "landnam-gate" /min python C:\landnam\gpu_gate.py --port 11500 --idle 300 --away 10 --video --lock "C:\crypto-agent\state\hbstatz-vision.lock"
echo Gate restarted. Status: C:\landnam\gate-status.txt
timeout /t 4 >nul
