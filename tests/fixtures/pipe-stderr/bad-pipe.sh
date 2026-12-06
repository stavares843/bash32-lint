#!/bin/bash
# min-bash: 4.0
# expect: 6:9
# Fails under bash before 4.0.
set -eu
echo hi |& cat >/dev/null
