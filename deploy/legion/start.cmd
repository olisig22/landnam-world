@echo off
rem Landnam uses the GPU only when nobody is at this computer (5 min without keyboard or mouse) and no video is playing.
start "landnam-gate" /min python C:\landnam\gpu_gate.py --port 11500 --idle 300 --away 5 --video --lock "C:\crypto-agent\state\hbstatz-vision.lock"
start "landnam-tunnel" /min cloudflared tunnel run --url http://localhost:11500 landnam-gpu
