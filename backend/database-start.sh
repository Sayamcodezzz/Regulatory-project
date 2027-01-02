#!/bin/sh
set -eu
# Use an explicit deployment password when provided. Otherwise generate a
# per-installation password shared only by the database and the API.
if [ -z "${POSTGRES_PASSWORD:-}" ]; then
  file=/run/regulacheck/password
  if [ ! -s "$file" ]; then
    if [ -s "${PGDATA}/PG_VERSION" ]; then
      echo "Existing database requires its original POSTGRES_PASSWORD or password volume." >&2
      exit 1
    fi
    umask 077
    od -An -N32 -tx1 /dev/urandom | tr -d ' \n' > "$file.tmp"
    test "$(wc -c < "$file.tmp")" -eq 64
    mv "$file.tmp" "$file"
    umask 022
  fi
  POSTGRES_PASSWORD=$(cat "$file")
  export POSTGRES_PASSWORD
fi
exec docker-entrypoint.sh postgres
