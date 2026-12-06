#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
echo hi >>/dev/null 2>&1
echo hi &>/dev/null
echo '&>>' "&>>" >/dev/null # cmd &>> file
