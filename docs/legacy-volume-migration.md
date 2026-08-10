# Migrate an earlier AXIS database volume

Use this guide only for a database volume initialized by the earlier Debian
database image.
The current Alpine image deliberately does not claim an in-place libc
collation migration.

This route keeps the old volume and creates a logical backup before writing to
a new volume.
It does not delete either volume.

## 1. Prepare values

Run from a current repository checkout.
Use the existing database password.

```bash
export POSTGRES_USER="${POSTGRES_USER:-axis}"
export POSTGRES_DB="${POSTGRES_DB:-axis}"
export AXIS_LEGACY_VOLUME="${AXIS_LEGACY_VOLUME:-axis_pgdata}"
export AXIS_NEW_VOLUME="${AXIS_NEW_VOLUME:-axis_pgdata_alpine}"
export AXIS_MIGRATION_DIR="$(mktemp -d)"
umask 077
```

Keep `POSTGRES_PASSWORD`, `AXIS_JWT_SECRET`, and the demo-user values from the
README in the same shell.

Stop processes that may be writing to the old database:

```bash
docker compose stop api worker migrate db
```

## 2. Export with the earlier runtime

The image reference is the exact digest used by the earlier repository
version.
It publishes no host port here.

```bash
docker run --name axis-legacy-export -d \
  --mount "source=${AXIS_LEGACY_VOLUME},target=/var/lib/postgresql/data" \
  -e POSTGRES_USER \
  -e POSTGRES_PASSWORD \
  -e POSTGRES_DB \
  pgvector/pgvector:pg16@sha256:a36250871de0833b8757561c72f2477ef1ddd1101afa4e617fb552e0de514c6b

docker exec axis-legacy-export \
  pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"

docker exec axis-legacy-export \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom \
  > "$AXIS_MIGRATION_DIR/axis.dump"

test -s "$AXIS_MIGRATION_DIR/axis.dump"
docker stop axis-legacy-export
```

If readiness fails, inspect `docker logs axis-legacy-export`.
Next: correct the legacy volume name or existing password, then retry.

## 3. Import into a new volume

Point Compose at the new volume and start only the database first:

```bash
export AXIS_PG_VOLUME_NAME="$AXIS_NEW_VOLUME"
docker compose up -d --build db --wait

docker compose exec -T db \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  --clean --if-exists --no-owner \
  < "$AXIS_MIGRATION_DIR/axis.dump"
```

Apply current migrations and start the full stack:

```bash
docker compose up -d --build --wait
curl --fail --silent "$AXIS_URL/api/v1/readyz"
PYTHONPATH=src python3 -m axis.walkthrough
```

The final two commands must report ready and a passed walkthrough.
If restore fails, keep both volumes and the protected dump unchanged.
Next: inspect the first `pg_restore` error before retrying.
