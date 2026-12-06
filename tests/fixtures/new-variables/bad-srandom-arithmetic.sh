#!/bin/bash
# min-bash: 5.1
# expect: 6:7
# Fails under bash before 5.1.
set -eu
r=$(( SRANDOM % 6 ))
