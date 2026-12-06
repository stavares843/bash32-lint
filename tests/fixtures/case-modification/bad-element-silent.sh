#!/bin/bash
# min-bash: 4.0
# expect: 7:3
# Fails under bash before 4.0.
set -eu
a=(Ab)
w=${a[0],,}
[ "$w" = ab ]
