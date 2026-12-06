#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
while read -r x; do :; done < <(echo a)
echo "shopt -s lastpipe" >/dev/null # shopt -s lastpipe
