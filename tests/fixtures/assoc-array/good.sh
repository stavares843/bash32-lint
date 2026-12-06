#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
keys=(k)
vals=(1)
declare -a indexed=(x)
declare -r frozen=1
echo 'declare -A m' "declare -A m" >/dev/null # declare -A m
cat <<"EOF" >/dev/null
declare -A m
EOF
