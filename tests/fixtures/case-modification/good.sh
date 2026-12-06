#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
v=a,b
echo '${v,,}' "\${v^^}" >/dev/null # ${v,,}
w=${v//,/;}
w=${v#^}
w=${v:-,}
cat <<'EOF' >/dev/null
${v,,} ${v^^}
EOF
