#!/bin/bash
# min-bash: 4.4
# expect: 7:14
# Fails under bash before 4.4.
set -eu
a=()
printf '%s' "${a[@]}"
