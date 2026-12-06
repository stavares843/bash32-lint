#!/bin/bash
# Runs under bash 3.2 and has no findings.
set -eu
a=()
printf '%s' ${a[@]+"${a[@]}"}
n=${#a[@]}
printf '%s' "${a[@]:-}"
echo '"${a[@]}"' >/dev/null # "${a[@]}" in a comment
echo "\${a[@]}" >/dev/null
cat <<'EOF' >/dev/null
"${a[@]}" ${a[*]}
EOF
printf '%s' "${BASH_SOURCE[@]}" >/dev/null
