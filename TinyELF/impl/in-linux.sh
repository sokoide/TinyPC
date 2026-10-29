#!/bin/bash
set -euo pipefail

machine=$1
shift
for command in orb orbctl; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "OrbStack command not found: $command" >&2
        exit 1
    fi
done
orbctl start "$machine" >/dev/null
directory=$(pwd -P)
directory=${directory//\'/\'\\\'\'}
if [ "$#" -eq 0 ]; then
    exec orb -m "$machine" -u root bash -lc "cd '$directory' && exec bash"
fi
arguments=
for argument in "$@"; do
    argument=${argument//\'/\'\\\'\'}
    arguments+=" '$argument'"
done
exec orb -m "$machine" -u root bash -lc "cd '$directory' && exec$arguments"
