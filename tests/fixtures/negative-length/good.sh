#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
v=abcdef
a=(abcdef)
w=${v:0:${#v}-1}
w=${v: -3}
w=${v: -3:2}
w=${a[0]:1:2}
w=${v:-a:-b}
w=${v:=x:-1}
w=${v:+y:-1}
echo '${v:0:-1}' "\${v:0:-1}" "$w" >/dev/null # ${v:0:-1}
