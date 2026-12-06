#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
x=1
printf -v x %s 2
declare -i n=1
export -n x
echo 'declare -n r=x' >/dev/null # local -n r=x
