#!/bin/bash
# Without set -u an empty array expands to nothing on every bash.
a=()
printf '%s' "${a[@]}"
