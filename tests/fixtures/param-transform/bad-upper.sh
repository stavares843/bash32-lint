#!/bin/bash
# min-bash: 5.1
# expect: 7:3
# Fails under bash before 5.1.
set -eu
v=a
w=${v@U}
