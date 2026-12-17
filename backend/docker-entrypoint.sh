#!/bin/sh
set -eu

# Docker creates a named-volume mount as root-owned. Initialise only the known
# runtime mount, then drop privileges before starting the application.
if [ "$(id -u)" = "0" ]; then
    mkdir -p /app/data/runtime
    chown -R triagent:triagent /app/data/runtime
    exec gosu triagent "$@"
fi

exec "$@"
