#!/bin/bash
# min-bash: 4.4
# expect: 7:3
# Fails under bash before 4.4.
set -eu
a=(x)
w=${a[0]@Q}
[ "$w" = "'x'" ]
