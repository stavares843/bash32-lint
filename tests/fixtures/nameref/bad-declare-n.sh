#!/bin/bash
# min-bash: 4.3
# expect: 7:9
# Fails under bash before 4.3.
set -eu
x=1
declare -n r=x
