#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
echo hi 2>&1 | cat >/dev/null
echo '|&' "|&" >/dev/null # cmd |& other
