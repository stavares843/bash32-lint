#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
read -r -p "" v <<< "y"
v=${v:-default}
read -r w <<< "-i"
echo 'read -i x v' >/dev/null # read -i
