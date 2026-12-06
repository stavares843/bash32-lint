#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
sleep 0 &
pid=$!
wait "$pid"
echo wait -n >/dev/null # wait -n
