#!/bin/bash
# Runs every fixture under the bash running this script: a bad-*.sh fixture must fail before its
# "# min-bash:" version and pass from it on, and every good*.sh fixture must pass.
set -u

dir=${1:-tests/fixtures}
have=$((BASH_VERSINFO[0] * 100 + BASH_VERSINFO[1]))
failures=0
count=0

for fixture in "$dir"/*/*.sh; do
  min=$(sed -n 's/^# min-bash: *//p' "$fixture")
  want=pass
  if [ -n "$min" ] && [ "$have" -lt $((${min%%.*} * 100 + ${min#*.})) ]; then
    want=fail
  fi
  if (cd "$(dirname "$fixture")" && "$BASH" "$(basename "$fixture")") >/dev/null 2>&1 </dev/null; then
    got=pass
  else
    got=fail
  fi
  count=$((count + 1))
  if [ "$want" != "$got" ]; then
    echo "FAIL $fixture: expected to $want under bash $BASH_VERSION, did $got"
    failures=$((failures + 1))
  fi
done

echo "bash $BASH_VERSION: $count fixtures, $failures unexpected"
[ "$failures" -eq 0 ]
