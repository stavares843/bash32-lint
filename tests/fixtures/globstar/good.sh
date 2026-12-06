#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
shopt -q globstar 2>/dev/null || true
shopt -s extglob nullglob
echo 'shopt -s globstar' >/dev/null # shopt -s globstar
