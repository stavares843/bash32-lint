#!/bin/bash
# min-bash: 4.0
# expect: 7:10
# Fails under bash before 4.0.
set -eu
case a in
  a) x=1 ;;&
  *) x=2 ;;
esac
