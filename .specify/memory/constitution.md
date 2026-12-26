<!--
Sync Impact Report (amendment scratch — remove before commit)
============================================================
Version change: unversioned template scaffold → 1.0.0 (initial ratification)
Modified principles (all five newly filled from placeholders):
  - I. FastAPI-Backed Service
  - II. SQLAlchemy ORM over SQLite
  - III. Vue3 Composition API + TypeScript Frontend
  - IV. Contract-Safe APIs
  - V. Test-First with Coverage Gate
Added sections:
  - "## Tech Stack" (template Section 2)
  - "## Quality Gates & Workflow" (template Section 3)
Removed sections: none
Follow-up TODOs: none
============================================================
-->

# Learning Assistant (学习助手) Constitution

## Core Principles

### I. FastAPI-Backed Service (NON-NEGOTIABLE)
The backend HTTP layer MUST be built exclusively with FastAPI. No alternative
Python web framework (Flask, Django, Bottle, raw aiohttp, etc.) may be introduced
for request handling. Rationale: a single, async-capable, OpenAPI-first framework
keeps the API contract uniform and enables automatic schema generation.

### II. SQLAlchemy ORM over SQLite (NON-NEGOTIABLE)
All persistence MUST go through SQLAlchemy ORM against a SQLite database.
- No raw SQL strings embedded in route handlers or service code.
- No switch to another RDBMS without a constitution amendment.
Rationale: the ORM gives portable, typed access; SQLite keeps local runs and
integration tests dependency-free.

### III. Vue3 Composition API + TypeScript Frontend (NON-NEGOTIABLE)
The frontend MUST be built with Vue 3, TypeScript, and Vite.
- All new components MUST use `<script setup>` Composition API; Options API is
  prohibited in new code.
- JavaScript-only `.js`/`.jsx` component files are prohibited; `.ts`/`.vue` with
  typed props/emits is required.
Rationale: type safety plus Composition API ensure maintainability and consistent
state handling across the learning-assistant UI (upload, chat, quiz, progress,
weekly report).

### IV. Contract-Safe APIs (NON-NEGOTIABLE)
Every backend endpoint MUST include:
- Full request parameter validation via Pydantic models (path, query, body).
- Uniform error handling: structured error payloads, correct HTTP status codes,
  no stack traces leaked to clients.
- OpenAPI schema auto-generated from the validated models.
Rationale: unvalidated input or ad-hoc errors cause silent data corruption and
integration drift.

### V. Test-First with Coverage Gate (NON-NEGOTIABLE)
Every feature MUST ship with both unit tests and integration tests.
- Automated test coverage MUST NOT drop below 85% (line coverage).
- The coverage gate blocks merges; exceptions require written justification and
  a constitution amendment.
Rationale: a hard coverage floor protects the learning-assistant core modules
(upload, chat, quiz, progress, weekly report) from regressions.

## Tech Stack

- Frontend: Vue 3 + TypeScript + Vite (build tool and dev server).
- Backend: Python + FastAPI.
- Database: SQLite, accessed exclusively via SQLAlchemy ORM.
- Code style: ESLint + Prettier on the frontend; an equivalent formatter/linter
  (black + ruff) on the backend, enforced in CI.

## Quality Gates & Workflow

- Lint/format gate: `eslint` + `prettier` MUST pass on the frontend; no
  `--no-verify` bypasses.
- API gate: every new or changed endpoint MUST declare Pydantic request/response
  models and a uniform error contract.
- Test gate: backend `pytest` and frontend Vitest MUST pass; overall coverage
  MUST remain ≥ 85%.
- Review gate: code review MUST verify constitution compliance before merge.

## Governance

This constitution supersedes all ad-hoc practices. Amendments:
- Require a pull request that edits this file and refreshes the Sync Impact
  Report at the top.
- Follow SemVer: MAJOR for backward-incompatible governance removals, MINOR for
  new principles/sections, PATCH for clarifications and wording fixes.
- Require compliance verification on every PR; added complexity must be
  justified in code review.

**Version**: 1.0.0 | **Ratified**: 2026-12-25 | **Last Amended**: 2026-12-25
