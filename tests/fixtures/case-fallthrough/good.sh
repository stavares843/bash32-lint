#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
case a in
  a) x=1 ;;
  b) x=2 ;;
esac
echo ';&' ";;&" >/dev/null # ;;&
