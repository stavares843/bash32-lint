#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
x=1
y=-v
[ -n "${x+set}" ]
[[ $y == -v ]]
echo a | grep -v b >/dev/null
echo '[[ -v x ]]' >/dev/null # [ -v x ]
