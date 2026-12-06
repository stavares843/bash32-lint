#!/bin/bash
# min-bash: 4.3
# expect: 7:6
# Fails under bash before 4.3.
set -eu
sleep 0 &
wait -n
