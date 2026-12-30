#!/usr/bin/env bash
set -eu
umask 077
cd "$(dirname "$0")/.."
session=yuseong-air-v4-collect
mkdir -p var/live
if tmux has-session -t "=$session" 2>/dev/null; then
    echo "$session already running" >&2
    exit 3
fi
tmux new-session -d -s "$session" -c "$PWD" 'umask 077; exec python3 -B -u -m airv4.collect >> var/live/collector.log 2>&1'
echo "$session $PWD/var/live/collector.log"
