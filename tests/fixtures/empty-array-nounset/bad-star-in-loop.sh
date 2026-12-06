#!/bin/bash
# min-bash: 4.4
# expect: 7:11
# Fails under bash before 4.4.
set -eu
a=()
for x in "${a[*]}"; do :; done
