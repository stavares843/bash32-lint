#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
echo coproc 'coproc cat' >/dev/null # coproc cat
x="coproc"
