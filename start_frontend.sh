#!/bin/bash
# Installs packages on first run, then starts the dashboard on http://localhost:3000
set -e
cd "$(dirname "$0")/client"
[ -d node_modules ] || npm ci
exec npm start
