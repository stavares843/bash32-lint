#!/bin/bash
# min-bash: 4.0
# expect: 8:1
# Fails under bash before 4.0.
set -eu
v=Ab
cat <<EOF >/dev/null
${v^^}
EOF
