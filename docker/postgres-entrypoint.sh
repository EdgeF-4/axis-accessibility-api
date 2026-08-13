#!/bin/sh
set -eu

fail() {
    printf 'Postgres startup failed: %s\nNext: %s\n' "$1" "$2" >&2
    exit 1
}

if [ "${1:-}" = "postgres" ]; then
    : "${PGDATA:?Error: PGDATA is required. Next: set it to a writable data directory and start the stack again.}"
    : "${POSTGRES_PASSWORD:?Error: POSTGRES_PASSWORD is required. Next: set it to a non-empty local value and start the stack again.}"

    db_user="${POSTGRES_USER:-postgres}"
    db_name="${POSTGRES_DB:-$db_user}"

    if [ ! -s "$PGDATA/PG_VERSION" ]; then
        mkdir_output=""
        if ! mkdir_output=$(mkdir -p "$PGDATA" /run/postgresql 2>&1); then
            fail \
                "the data or socket directory could not be created: $mkdir_output" \
                "make PGDATA and /run/postgresql writable by the container user, then restart the stack"
        fi
        chmod_output=""
        if ! chmod_output=$(chmod 0700 "$PGDATA" 2>&1); then
            fail \
                "the data directory permissions could not be secured: $chmod_output" \
                "make the PGDATA volume owned by the container user, then restart the stack"
        fi

        # initdb reads the password from standard input so it never appears in
        # the process list or a persistent file.
        # shellcheck disable=SC2086
        init_output=""
        if ! init_output=$(printf '%s\n' "$POSTGRES_PASSWORD" | initdb \
            --username="$db_user" \
            --pwfile=/dev/stdin \
            ${POSTGRES_INITDB_ARGS:-} 2>&1); then
            fail \
                "initdb did not initialize PGDATA: $init_output" \
                "inspect the PGDATA ownership and POSTGRES_INITDB_ARGS, correct them, then restart the stack"
        fi

        if ! printf '\nhost all all all scram-sha-256\n' >> "$PGDATA/pg_hba.conf"; then
            fail \
                "pg_hba.conf could not be updated" \
                "make the PGDATA volume writable by the container user, then restart the stack"
        fi

        start_log="$PGDATA/bootstrap-start.log"
        if ! pg_ctl -D "$PGDATA" -l "$start_log" \
            -o "-c listen_addresses='' -c unix_socket_directories='/run/postgresql'" \
            -w start >/dev/null 2>&1; then
            start_output=$(tail -n 20 "$start_log" 2>/dev/null || true)
            fail \
                "the temporary database did not start: $start_output" \
                "inspect PGDATA/postgresql.conf and the volume permissions, then restart the stack"
        fi
        if [ "$db_name" != "postgres" ]; then
            create_output=""
            if ! create_output=$(createdb --host=/run/postgresql --username="$db_user" "$db_name" 2>&1); then
                fail \
                    "database '$db_name' could not be created: $create_output" \
                    "verify POSTGRES_USER and POSTGRES_DB, then recreate the local volume and restart the stack"
            fi
        fi
        stop_output=""
        if ! stop_output=$(pg_ctl -D "$PGDATA" -m fast -w stop 2>&1); then
            fail \
                "the temporary database did not stop cleanly: $stop_output" \
                "inspect the Postgres log, stop the container, and retry with a healthy local volume"
        fi
    fi

    set -- postgres -c "listen_addresses=*" -c "unix_socket_directories=/run/postgresql"
fi

if ! exec "$@"; then
    fail \
        "the requested database command could not start" \
        "verify the image contains the requested executable and rerun the container"
fi
