# ADR-0005: Verified local reference mode

- **Status:** Accepted
- **Date:** 2026-08-10
- **Deciders:** Repository maintainers
- **Supersedes:** Runtime portions of ADR-0003 and ADR-0004

## Context

The repository implemented useful storage, reconciliation, and API pieces,
but its documented production extraction and semantic-search paths were not
wired into the default worker. A new clone also lacked a migration and seed
step, so the published walkthrough could not authenticate.

## Decision

The supported default is a deterministic, local reference workflow:

- A bounded phrase extractor demonstrates the full asynchronous ingestion
  path without a paid service.
- A shared feature-hash embedder supports dependency-free lexical ranking in
  both ingestion and search.
- Bootstrap applies migrations and seeds the catalog before API startup.
- Job submission commits before enqueueing and reports broker failure.
- Idempotency keys are unique within a venue, not across unrelated venues.

The existing external adapter remains an extension point. It is not selected
by the default worker. The compatibility route containing `semantic` in its
path is documented as lexical until a separately verified semantic provider
is introduced.

## Alternatives considered

A general extraction provider as the default was rejected for reference mode.
It would increase phrase coverage, but the proof would need a paid credential
and its output would not be stable enough for a literal acceptance command.

A shared accessibility-data service was rejected as the repository's product
shape. Such a service needs maintained live sources, data-sharing governance,
and an operating organization. This repository instead proves the contract an
integration would use before selecting that service.

An HTML accessibility scanner was rejected as a category mismatch. Page
scanners evaluate user interfaces against accessibility rules. This system
models evidence-backed accessibility facts about physical venues.

## Consequences

The cold walkthrough is reproducible and free, and its claims match observable
behavior. The demo extractor has deliberately narrow recall and the lexical
ranker does not infer meaning. A production offering still needs a verified
general extractor, production operations, and evaluation against representative
accessibility language.
