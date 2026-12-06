#!/bin/bash
# min-bash: 4.2
# expect: 7:3
# Fails under bash before 4.2.
set -eu
a=(1 2)
v=${a[-1]}
