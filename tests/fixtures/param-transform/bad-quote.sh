#!/bin/bash
# min-bash: 4.4
# expect: 7:3
# Fails under bash before 4.4.
set -eu
v=a
w=${v@Q}
