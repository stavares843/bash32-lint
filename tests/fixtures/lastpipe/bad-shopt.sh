#!/bin/bash
# min-bash: 4.2
# expect: 6:10
# Fails under bash before 4.2.
set -eu
shopt -s lastpipe
