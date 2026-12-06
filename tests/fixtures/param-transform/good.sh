#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
v=a
host=example.org
echo "${v}@Q" "user@${host}" '${v@Q}' >/dev/null # ${v@Q}
w=${v:-@Q}
printf -v w '%q' "$v"
