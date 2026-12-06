#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
a=(1 2)
v="${a[@]: -1}"
v=${a[${#a[@]}-1]}
i=1
v=${a[i-1]}
a[${#a[@]}-1]=3
echo '${a[-1]}' "\${a[-1]}" >/dev/null # a[-1]=3
