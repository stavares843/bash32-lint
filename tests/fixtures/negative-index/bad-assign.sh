#!/bin/bash
# min-bash: 4.3
# expect: 7:1
# Fails under bash before 4.3.
set -eu
a=(1 2)
a[-1]=3
