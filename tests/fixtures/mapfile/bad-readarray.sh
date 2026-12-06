#!/bin/bash
# min-bash: 4.0
# expect: 6:1
# Fails under bash before 4.0.
set -eu
readarray -t lines < /dev/null
