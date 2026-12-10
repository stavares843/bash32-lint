#!/bin/bash
# Runs under bash 3.2 and has no findings: every array expanded here has elements by then.
set -eu
name=world
greeting=(hello "$name")
printf '%s\n' "${greeting[@]}" >/dev/null
greeting+=(again)
list() {
  local items=(
    "one two"
    three
  )
  printf '%s\n' "${items[@]}" >/dev/null
}
list
if [ -n "$name" ]; then
  inner=(x)
  printf '%s\n' "${inner[*]}" >/dev/null
fi
failed=()
failed+=("$name")
if [[ ${#failed[@]} -gt 0 ]]; then
  printf '%s\n' "${failed[@]}" >/dev/null
fi
if (( ${#failed[@]} )); then
  echo "${failed[*]}" >/dev/null
fi
