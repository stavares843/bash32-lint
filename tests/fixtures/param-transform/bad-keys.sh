#!/bin/bash
# min-bash: 5.2
# expect: 7:4
# Fails under bash before 5.2.
set -eu
a=(x)
w="${a[@]@k}"
[ "$w" = "0 x" ]
