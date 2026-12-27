#!/bin/sh
set -eu

# Docker creates a named-volume mount as root-owned. Cloud filesystems can
# enforce their own identity or disallow chown; operators must provision those
# mounts for the application user and opt out of ownership changes.
if [ "$(id -u)" = "0" ]; then
    if [ "${TRIAGE_MANAGE_RUNTIME_OWNERSHIP:-true}" = "true" ]; then
        mkdir -p /app/data/runtime
        chown -R triagent:triagent /app/data/runtime
    fi
    exec gosu triagent "$@"
fi

exec "$@"
