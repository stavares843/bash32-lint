#!/bin/bash
# min-bash: 4.4
# expect: 8:1
# Fails under bash before 4.4.
set -eu
a=()
cat <<EOF >/dev/null
${a[@]}
EOF
