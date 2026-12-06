#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
t=${EPOCHSECONDS:-$(date +%s)}
r=$RANDOM
echo '$SRANDOM' "\$EPOCHREALTIME" >/dev/null # $EPOCHSECONDS
cat <<'EOF' >/dev/null
$SRANDOM ${EPOCHSECONDS}
EOF
