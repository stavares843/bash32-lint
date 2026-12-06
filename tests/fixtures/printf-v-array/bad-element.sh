#!/bin/bash
# min-bash: 4.1
# expect: 6:11
# Fails under bash before 4.1.
set -eu
printf -v 'a[1]' %s x
