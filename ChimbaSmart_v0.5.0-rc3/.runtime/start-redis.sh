#!/bin/bash
cd /workspaces/Chimba-smart-/ChimbaSmart_v0.5.0-rc3
nohup docker compose up -d redis \
  > .runtime/redis-start.log 2>&1 \
  < /dev/null &
echo $! > .runtime/redis-start.pid
