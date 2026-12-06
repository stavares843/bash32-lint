#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
printf -v tmp %s x
a=()
a[1]=$tmp
printf '%s\n' 'a[1]' >/dev/null # printf -v a[1] x
