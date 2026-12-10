#!/bin/bash
# min-bash: 4.4
# expect: 16:16 18:52 19:14 19:24
# Fails under bash before 4.4: each of these arrays can be empty where it is expanded.
set -eu
empty=
a=(x)
a=()
b=($empty)
shopt -s nullglob
c=(*.no-such-file)
shopt -u nullglob
d=(y)
if [[ ${#d[@]} -gt 0 ]]; then
  d=()
  printf '%s' "${d[@]}"
fi
if [[ ${#a[@]} -gt 0 ]]; then :; else printf '%s' "${a[@]}"; fi
printf '%s' "${b[@]}" "${c[@]}"
