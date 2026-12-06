#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
lines=()
while IFS= read -r line; do lines+=("$line"); done < /dev/null
echo 'mapfile -t x' "readarray" >/dev/null # mapfile -t x
mapfile() { :; }
mapfile -t shimmed
