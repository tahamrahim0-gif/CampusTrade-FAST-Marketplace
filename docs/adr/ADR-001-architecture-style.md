# ADR-001: Architecture style – modular monolith with a server-rendered web layer

* **Status:** Accepted
* **Date:** 9 November 2026
* **Revised:** 15 November 2026 (stack decision made explicit and justified; enforcement of module boundaries added)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

CampusTrade is a website for FAST students (C-01). It is built by three people in one semester (C-04), has to work on Chrome and Safari on phone and desktop (NFR-04, compatibility part), and must not depend on any paid or external service apart from email (C-02, C-03). Roughly 1,000 Active Listings and one searching user are our performance target (NFR-03), so scale is not the problem. The problem is that the rules are tightly connected: a Deal changes balances, the Listing status and the expiry at once (FR-09, FR-10, FR-16, BR-21, BR-23), and NFR-04 (reliability part) says this must never be half-applied.

**Drivers:** NFR-04 (reliability and compatibility parts), C-04, C-01, NFR-03, FR-09/10/16.

## Alternatives considered

### Architectural style

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Single “everything in one layer” MVC app** | Fastest to start | No boundaries. An AI agent will put Deal rules inside page handlers and Listing queries inside Escrow. Hard to test boundary cases. |
| **B. Microservices (Accounts, Listings, Escrow, …)** | Strong isolation | A Deal change would span services, so NFR-04 (reliability) would need distributed transactions or sagas. Three people cannot run and debug several services. Far more infrastructure than 1,000 Listings need. |
| **C. SPA front end + separate JSON API** | Clean API, good for a future mobile app | Mobile app is a non-goal. Two codebases, duplicated validation, CORS and token handling for no requirement. |
| **D. Modular monolith, server-rendered pages** | One deployable, one database transaction when a Deal changes, still has enforced module boundaries | Boundaries are only as strong as our discipline, so we need rules for the AI agent (`AGENTS.md`) and an automated check. |

### Language and framework (needed so that `AGENTS.md` can name an agreed stack)

| Option | For | Against |
| :--- | :--- | :--- |
| **1. Python + Django** | Built-in database transactions with row locking (`atomic`, `select_for_update`), sessions, server-rendered templates, migrations, management commands (needed for Admin creation, BR-18) and PostgreSQL full-text search support, all without extra libraries | Django’s default “one app does everything” habits can erode module boundaries; the agent must be told not to follow them (see `AGENTS.md`). |
| **2. Python + Flask** | Small and flexible | Sessions, ORM, migrations and forms must be assembled from separate libraries: more choices for the agent to make silently, which is what we want to avoid. |
| **3. Node.js + Express** | One language with browser code | Same assembly problem as Flask; no benefit because pages are server-rendered and there is no SPA. |

## Decision

We build CampusTrade as a modular monolith: one deployable application made of the modules listed in `architecture.md` (`Accounts`, `Listings` (including Search), `Messaging`, `Escrow`, `Moderation`, `Notifications`, `Scheduler`) plus a thin Web layer, a small Shared kernel and a `config` package that only wires modules together (ports, Clock, settings; see ADR-007). Pages are rendered on the server.

Stack: **Python with Django (server-rendered templates) and PostgreSQL** (ADR-002). Django is only the framework underneath the modules; module boundaries do not follow Django’s default habits. Each module is a top-level package with a public interface file (`<module>/api`) and private internals.

Boundaries are checked automatically: a small test that parses imports with Python’s standard library (`ast`) fails the build if an import breaks the allowed-dependency list in `architecture.md` §6 (rule X-1 in `AGENTS.md`). It needs no new dependency. Code review is the second line of defence.

## Rationale

D is the only option that gives us both a real atomic Deal change and clear boundaries. Microservices would solve a scaling problem we do not have and create a consistency problem we do. Option A is what we would get by default from an AI agent without instructions, which is exactly what this deliverable is meant to prevent. Django is chosen over Flask and Express because it already provides transactions, sessions, templates and migrations, so fewer technology choices are left open to the agent.

## Consequences

* **Good:** Deal start/release/refund is one database transaction (see ADR-003). One thing to deploy and demo. Easy to test with an injected clock.
* **Good:** Modules can later be split out because they only talk through public interfaces.
* **Bad:** Nothing in Python technically stops a module importing another’s internals. We handle this with the import rules in `AGENTS.md`, the automated import test (X-1) and code review.
* **Bad:** Server-rendered pages mean a later mobile app would need an API added. Accepted, mobile is a non-goal.
* If the stack ever changes, only the “Stack” sentence of this ADR and `AGENTS.md` section 6 change; the style does not.
