# AXIS Accessibility Fact Contract Lab

AXIS is a self-hosted accessibility-fact contract lab for product and data
teams deciding how venue descriptions should become typed, reviewable records.
It exists to prove taxonomy, evidence, queue, idempotency, review, and failure
contracts locally before a team pays for a shared data network or a
probabilistic extraction service.

## The decision this repository supports

Use AXIS to answer one question:

Can our product accept venue text, preserve its evidence, route uncertain
facts, reconcile sources, and serve a stable accessibility profile?

The verified local path includes:

- Authenticated venue creation and reads.
- Durable submission to a Redis-backed worker.
- Eight deterministic affirmative phrase rules.
- Evidence, confidence, provenance, review, reconciliation, and a DLQ.
- Postgres full-text search and lexical vector ranking.
- Request IDs, bounded metric labels, health checks, and tracing hooks.

This is a different category from an HTML accessibility scanner.
Those tools test pages against accessibility rules.
AXIS models physical venue facts.

This is also different from a shared accessibility-data network.
Those services distribute live datasets.
AXIS is a local reference contract with no hosted dataset.

## Five-minute proof

You need Docker with Compose and Python 3.12 or newer.

Generate local-only values.
These commands do not print them:

```bash
export POSTGRES_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
export AXIS_JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export AXIS_DEMO_USER_EMAIL="demo@example.com"
export AXIS_DEMO_USER_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')"
export AXIS_URL="http://127.0.0.1:${AXIS_HOST_PORT:-18000}"
```

Start the complete local stack:

```bash
docker compose up -d --build --wait
```

Run the executable proof:

```bash
PYTHONPATH=src python3 -m axis.walkthrough
```

Success looks like this:

```text
ready=ok job=succeeded facts=3 expected_facts=present ranked=yes elapsed_seconds=1.2
```

The proof obtains a token without printing it.
It creates a venue, submits durable work, waits for the worker, verifies three
stored facts, and confirms that lexical ranking returns the venue.

The bootstrap service applies migrations and seeds roles and taxonomy data.
It creates only the walkthrough user supplied through the shell.
Postgres and Redis expose no host ports.
The API binds to loopback.

Stop the stack while preserving its local data:

```bash
docker compose stop
```

## Claim evidence

The five-minute proof demonstrates auth, venue creation, the real broker and
worker path, persistence, three evidence-backed facts, and lexical ranking.

The published phrase and negation contract is executable without Docker:

```bash
uv sync --extra dev --frozen
uv run python -m axis.contract
```

Expected result:

```text
demo_contract=passed version=1.0.0 cases=12 supported_attributes=8
```

The review, reconciliation, retry, and DLQ claims have focused tests:

```bash
uv run pytest \
  tests/integration/test_ingestion_api.py \
  tests/integration/test_ingestion_pipeline.py \
  tests/integration/test_review_api.py \
  tests/integration/test_dlq_replay.py
```

The network boundary and service build or image selections are visible in
resolved Compose configuration:

```bash
docker compose config
```

Run every repository check:

```bash
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy --strict src tests
uv run pytest
uv lock --check
uv lock --upgrade --dry-run
```

## Explicit limits and non-goals

The default extractor recognizes only these affirmative phrases:

- `step-free entrance`
- `roll-in shower`
- `fold-down seat` or `shower seat`
- `accessible parking`
- `hearing loop`
- `braille signage`
- `visual fire alarm`
- `guide dogs welcome` or `service dogs welcome`

It rejects documented nearby negations.
It does not understand arbitrary paraphrases or general venue prose.

The compatibility route `/venues/search/semantic` is lexical feature hashing.
It does not infer semantic meaning.

An external extraction adapter exists and is stub-tested.
The default worker does not select it.
No paid or live provider call is part of the proof.

Do not use this repository when you need:

- WCAG or HTML page auditing.
- A live shared venue dataset.
- General-language extraction with measured production recall.
- A hosted service or a support commitment.
- A production guide for TLS, backups, retention, key rotation, or identity.
- Proven same-key coordination across multiple API replicas.

Do not deploy it with sensitive venue data until those production controls
are designed and verified.

## Failure guide

### Docker cannot allocate a network

Error:

```text
failed to create network: all predefined address pools have been fully subnetted
```

Cause:

The Docker host has consumed its configured bridge address pools.
The application has not started yet.

Fix:

List existing user-defined bridge networks and choose an empty one:

```bash
docker network ls --filter driver=bridge --format '{{.Name}}'
docker network inspect YOUR_EXISTING_EMPTY_NETWORK --format '{{json .Containers}}'
```

The inspect command must return `{}`.
Then use the supplied recovery override:

```bash
export AXIS_EXISTING_NETWORK=YOUR_EXISTING_EMPTY_NETWORK
docker compose \
  -f docker-compose.yml \
  -f compose.existing-network.yml \
  up -d --build --wait
PYTHONPATH=src python3 -m axis.walkthrough
```

If no empty network exists, configure a larger Docker default address pool
using the Docker documentation for your operating system.

### The API returns HTTP 401

Error:

```text
missing credentials. Next: Get a current bearer token from POST /api/v1/auth/token, then retry.
```

Cause:

The request has no bearer token, or its token is invalid or expired.

Fix:

Rerun the proof to obtain and use a token without logging it:

```bash
PYTHONPATH=src python3 -m axis.walkthrough
```

An integrating client should call `POST /api/v1/auth/token`, keep both returned
tokens out of logs, and replace them after refresh-token reuse or expiry.

### Readiness returns HTTP 503

Error:

```text
{"status":"degraded","checks":{"db":"down: ... Next: ...","redis":"down: ... Next: ..."}}
```

Cause:

Postgres, Redis, or the schema migration is not ready.

Fix:

```bash
docker compose ps
docker compose logs migrate db redis
docker compose up -d --wait
curl --fail --silent "$AXIS_URL/api/v1/readyz"
```

Follow the `Next:` instruction in the failing check.

### Queue submission returns HTTP 503

Error:

```text
ingestion broker unavailable; retry the same key. Next: Check /api/v1/readyz, wait for Retry-After, then retry the same request.
```

Cause:

The API committed the queued job, but Redis did not accept the work message.

Fix:

```bash
docker compose up -d redis worker --wait
curl --fail --silent "$AXIS_URL/api/v1/readyz"
```

Repeat the original request with the same `Idempotency-Key`.
The durable job row prevents a duplicate job.

### Compose reports that the worker is unhealthy

Error:

```text
container axis-worker-1 is unhealthy
```

Cause:

The worker cannot update its Redis health record, or Redis is not responding
within the bounded healthcheck window.

Fix:

```bash
docker compose logs worker redis
docker compose exec worker arq --check axis.ingestion.tasks.WorkerSettings
docker compose up -d redis worker --wait
```

The check must report `Health check successful`.
If it does not, follow the Redis error in the worker log before retrying.

### A worker job reaches the DLQ

Error:

`GET /api/v1/jobs/{job_id}` returns `status=dlq`, `dlq_present=true`, and an
`error` field whose `Next:` instruction names the replay route.

Cause:

The extractor or persistence path exhausted its bounded retries.

Fix:

Correct the provider or data condition first.
Then call `POST /api/v1/dlq/{job_id}/replay` with `ingest:run` scope.
This focused test proves the failure and replay path:

```bash
uv run pytest tests/integration/test_dlq_replay.py -q
```

### An older database reports a collation warning

Error:

```text
database "axis" has no actual collation version, but a version was recorded
```

Cause:

An earlier repository version initialized the database with a Debian runtime.
The current vulnerability-clean database image uses Alpine.
The files can be readable while libc collation metadata is not portable.

Fix:

Do not treat that in-place start as verified.
Stop it and follow
[the logical volume migration](docs/legacy-volume-migration.md) into a new
named volume before continuing.

## Design decision and trade

The default is deterministic reference mode.
It chooses a small phrase contract and lexical feature hashing instead of a
hosted extractor and semantic model.

The benefit is a free, repeatable proof with stable expected output.
The cost is narrow recall and no inference across paraphrases.
That trade is deliberate because this repository evaluates integration
contracts, not production extraction quality.

[ADR-0005](docs/adr/0005-verified-reference-mode.md) records the decision,
alternatives, and consequences.

## Existing Compose data

Fresh installations use `axis_pgdata` and `axis_redisdata` by default.
The database runtime keeps UID and GID 999 for filesystem compatibility, but
an in-place move from the earlier Debian database image is not supported
because libc collation metadata differs.

For earlier database data, use
[the logical volume migration](docs/legacy-volume-migration.md).
It preserves the old named volume and imports into a new one.

For data already created by the current Alpine database image, set
`POSTGRES_PASSWORD` to the database's existing value on first start.

To rotate it without displaying it:

```bash
docker compose up -d db
docker compose exec db psql -U "${POSTGRES_USER:-axis}" -d "${POSTGRES_DB:-axis}"
```

Run `\password` in that interactive session and enter the replacement twice.
Then update the shell variable and start the full stack.

Parallel installations can set unique `AXIS_PG_VOLUME_NAME` and
`AXIS_REDIS_VOLUME_NAME` values.

Migration 0005 clears derived vectors from the older vector space.
Stored facts remain intact.
Resubmit venue text to rebuild lexical ranking vectors.

## Architecture and license

Runtime boundaries and schema detail are in
[ARCHITECTURE.md](./ARCHITECTURE.md).

Decision records are in [docs/adr](./docs/adr/).

MIT. See [LICENSE](./LICENSE).

<!-- Legacy design narrative retained in source history below. It is hidden
from rendered buyers because several roadmap statements predate the verified
runtime described above.

# AXIS — Accessibility Intelligence API

> **The structured-data and AI-extraction layer behind disability-aware search.**
> Turn unstructured venue prose into a typed, queryable accessibility taxonomy —
> with provenance, confidence, reconciliation, and semantic search.

[![CI](https://github.com/EdgeF-4/axis-accessibility-api/actions/workflows/ci.yml/badge.svg)](https://github.com/EdgeF-4/axis-accessibility-api/actions/workflows/ci.yml)
[![Coverage ≥85%](https://img.shields.io/badge/coverage-%E2%89%A585%25-brightgreen.svg)](#)
[![mypy --strict](https://img.shields.io/badge/mypy-strict-1f5082.svg)](http://mypy-lang.org/)
[![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64.svg)](https://github.com/astral-sh/ruff)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688.svg)](https://fastapi.tiangolo.com/)
[![Postgres 16 + pgvector](https://img.shields.io/badge/postgres-16%20%2B%20pgvector-336791.svg)](https://www.postgresql.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## The problem

≈ 1.3 billion people live with a disability. The accessibility data they need
to make a booking decision — *step-free entrance, roll-in shower, hearing
loop, braille signage, door width in cm* — lives almost exclusively in
**unstructured prose** written for a non-disabled reader. A wheelchair user
trying to find a hotel filters by star rating and breakfast included; they
cannot filter by "step-free entrance" because there is no field to filter on.

## What AXIS does

AXIS is the API that fixes the data layer.

1. **Ingest** unstructured venue text via partner integration or upload.
2. **Extract** structured candidate datapoints with Claude under a strict
   JSON contract validated against a versioned taxonomy.
3. **Score & route** — high-confidence facts persisted with full provenance;
   low-confidence facts land in a human-review queue.
4. **Reconcile** conflicting sources by a documented precedence policy
   (`human > partner_feed > ai_extraction`).
5. **Serve** the result through a versioned REST API with full-text,
   attribute, and semantic similarity search.

It is **not** a booking engine, a review product, or a chatbot. It is the
data + intelligence layer behind any product that needs to make physical-
world accessibility searchable.

## Architecture

```mermaid
flowchart LR
  subgraph public[Public]
    C[Partner / Consumer]
  end
  subgraph axis[AXIS]
    A[FastAPI api]
    W[ARQ worker]
    R[(Redis)]
    D[(Postgres 16<br/>+ pgvector<br/>+ tsvector)]
  end
  L[(Claude API)]
  C -->|HTTPS| A
  A --> D
  A -->|enqueue| R
  W -->|dequeue| R
  W --> D
  W -.->|extract| L
```

Full design — domain model, ERD, ingestion pipeline sequence, RBAC model,
observability strategy — lives in **[ARCHITECTURE.md](./ARCHITECTURE.md)**.
Per-decision rationale lives under **[docs/adr/](./docs/adr/)**.

## Design principles

These are load-bearing. Every PR is held against them.

1. **LLM only where input is fuzzy.** Identity, persistence, RBAC,
   reconciliation, and pagination are deterministic code. The Anthropic SDK
   is allowed only under `axis.extraction.*` — enforced by a build-failing
   import-discipline test. See [ADR-0003](docs/adr/0003-llm-scope.md).
2. **Provenance is first-class.** Every datapoint carries `(source,
   confidence, evidence)`. Conflicts are surfaced, not overwritten.
3. **Taxonomy as data.** Categories, attributes, units, and value types are
   tables — versioned, queryable, the validation contract for ingestion.
4. **Idempotent ingestion or it didn't happen.** Every job carries an
   `Idempotency-Key`. Re-runs never double-write.
5. **Lose nothing.** Terminal failures land in a DLQ with full payload.
   Low-confidence candidates land in a human-review queue.
6. **Boring storage, sharp queries.** One database — Postgres — for
   relational, full-text (tsvector), and semantic search (pgvector HNSW).
7. **One enforcement point for authorization.** `require_scope` is the
   only allowed gate. Inline `if user.is_admin` / `if scope in …` checks
   fail the build.

## 60-second walkthrough

```bash
# 1. Configure
cp .env.example .env
# (set ANTHROPIC_API_KEY and AXIS_JWT_SECRET to real values)

# 2. Bring up the stack
docker compose up -d
# api, worker, postgres + pgvector, redis — all healthy

# 3. OpenAPI lives at:
open http://localhost:8000/docs
```

Once it's up, a complete partner integration looks like this:

```bash
# Mint an editor user (one-time, via the seeded role catalogue):
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -d "username=alice@example.com&password=secret" | jq -r .access_token)

# Create a venue:
VENUE=$(curl -s -X POST http://localhost:8000/api/v1/venues \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"Hotel Central","venue_type":"hotel","country_code":"DE",
       "description":"Step-free entrance and roll-in shower."}' | jq -r .id)

# Enqueue an AI ingestion job (note the Idempotency-Key — required):
curl -s -X POST "http://localhost:8000/api/v1/venues/$VENUE/ingest" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "Idempotency-Key: import-2026-05-28-001" \
  -d '{"text":"Step-free entrance from the street; bathroom has a roll-in shower with a fold-down seat."}'

# After the worker drains:
curl -s "http://localhost:8000/api/v1/venues/$VENUE" \
  -H "Authorization: Bearer $TOKEN" | jq '.datapoints'
# -> [
#      {"attribute_key":"step_free_entrance","value":true, "provenance":"ai_extraction", ...},
#      {"attribute_key":"roll_in_shower",   "value":true, "provenance":"ai_extraction", ...}
#    ]

# Find venues with a similar accessibility profile:
curl -s "http://localhost:8000/api/v1/venues/search/semantic?q=roll-in%20shower%20step-free" \
  -H "Authorization: Bearer $TOKEN" | jq '.items[0:3]'
```

## Build phases

| Phase | Scope                                                                  | Status |
| ----- | ---------------------------------------------------------------------- | ------ |
| 0     | Repo scaffold, ARCHITECTURE.md, ADR-0001                               | ✅      |
| 1     | Domain model + Alembic migrations + taxonomy seed (UUID v7, ADR-0002)  | ✅      |
| 2     | Auth (JWT + refresh rotation) + RBAC scopes                            | ✅      |
| 3     | Read API: venues CRUD + FTS + cursor pagination + OpenAPI              | ✅      |
| 4     | AI ingestion pipeline (extract + idempotency + DLQ + circuit breaker)  | ✅      |
| 5     | Human-in-the-loop review queue + DLQ replay                            | ✅      |
| 6     | pgvector embeddings + semantic search (ADR-0004)                       | ✅      |
| 7     | Observability — structlog + OTel + Prometheus                          | ✅      |
| 8     | GitHub Actions CI, coverage gate ≥85%, README polish                   | ✅      |
| 9     | Profile presentation (pinned flagship)                                 | next   |

## Stack

| Layer              | Choice                                                       |
| ------------------ | ------------------------------------------------------------ |
| Language           | Python 3.12                                                  |
| Web                | FastAPI                                                      |
| ORM                | SQLAlchemy 2.0 (async)                                       |
| Migrations         | Alembic                                                      |
| Validation         | Pydantic v2                                                  |
| Database           | PostgreSQL 16 + pgvector                                     |
| Search             | Postgres FTS (tsvector) + pgvector HNSW                      |
| Cache / broker     | Redis 7                                                      |
| Jobs               | ARQ (async-native)                                           |
| LLM                | Anthropic Claude (behind `ExtractorProvider` adapter)        |
| Embeddings         | sentence-transformers `all-MiniLM-L6-v2` (ADR-0004)          |
| Auth               | OAuth2 password + JWT + refresh rotation                     |
| Observability      | structlog (JSON) + OpenTelemetry + Prometheus `/metrics`     |
| Tests              | pytest + pytest-asyncio + testcontainers + httpx             |
| Lint / type        | ruff + mypy --strict                                         |

Stack rationale: [ADR-0001](docs/adr/0001-stack-selection.md).

## Repository layout

```
axis-accessibility-api/
├── ARCHITECTURE.md            # source of truth for design
├── docs/
│   └── adr/                   # MADR records, per-decision
├── src/axis/
│   ├── api/v1/                # HTTP surface (FastAPI routers)
│   ├── auth/                  # JWT, refresh, principal, RBAC
│   ├── db/                    # SA mappers, migrations, queries, seed
│   ├── domain/                # framework-free types + reconcile rule
│   ├── extraction/            # ExtractorProvider — only path to Anthropic
│   ├── embeddings/            # EmbeddingProvider — Fake + Local
│   ├── ingestion/             # 6-stage pipeline orchestrator
│   ├── observability/         # structlog, tracing, metrics, middleware
│   └── seed/                  # v1 controlled vocabulary
└── tests/                     # unit + integration (testcontainers)
```

A few rules baked into the layout:

- `axis.domain` is framework-free — no FastAPI, no SQLAlchemy.
- `axis.extraction` is the **only** package allowed to import `anthropic`.
- Alembic migrations ship inside the wheel under `src/axis/db/migrations/`.
- `tests/test_import_discipline.py` fails the build on any drift.

## License

MIT — see [LICENSE](./LICENSE).

-->
