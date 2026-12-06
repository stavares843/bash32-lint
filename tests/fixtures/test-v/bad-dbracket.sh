#!/bin/bash
# min-bash: 4.2
# expect: 7:4
# Fails under bash before 4.2.
set -eu
x=1
[[ -v x ]]
