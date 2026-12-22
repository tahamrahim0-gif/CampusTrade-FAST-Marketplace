# ADR-002: Data persistence – one PostgreSQL database, tables owned by modules

* **Status:** Accepted
* **Date:** 9 November 2026
* **Revised:** 15 November 2026 (added the rule that search must also respect expiry time and moderation hiding)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

We have to store Users, Listings, photos, messages, Deals, simulated balances, Disputes, Reports and queued emails. NFR-04 (reliability) demands that a Deal change is never lost or half-applied, even if the server restarts. NFR-03 demands search results within 2 seconds for 1,000 Listings. The money is simulated (C-02) but the balances still need to add up exactly (BR-21).

**Drivers:** NFR-04 (reliability), NFR-03, BR-21, FR-04 (search over title, description, Category), C-02.

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. SQLite** | Zero setup | Weak when the web server and the scheduler write at the same time; locking surprises during the demo; weaker text search. |
| **B. MongoDB (document DB)** | Flexible documents | A Deal touches a balance, a Deal and a Listing at once. Multi-document transactions are possible but not natural; we would be fighting the tool. |
| **C. Separate database per module** | Very strong boundaries | A Deal change would span databases: no single transaction. |
| **D. One PostgreSQL database, each module owns its tables** | Real ACID transactions, built-in full-text search, constraints (e.g. balance ≥ 0) enforced by the database | A single point of failure; needs a server to be installed. |

## Decision

One PostgreSQL database. Every table belongs to exactly one module, and only that module reads or writes it. Other modules use the owner’s public interface, never its tables. Photos are stored as files behind a small storage interface (owned by `Listings`); only the file name and Listing id are in the database.

Money is stored as whole PKR integers (no floating point). A database constraint rejects a negative available or held amount, and a unique constraint allows at most one wallet per User. Time values are stored in UTC.

Search is a read-only query inside `Listings` over its own table. It returns a Listing only if its status is Active, it is not hidden by moderation (ADR-003, hidden flag), and its stored `expires_at` is later than the current `Clock` time, so that a Listing whose expiry job has not yet run is still not shown.

## Rationale

The most demanding requirement is NFR-04 (reliability), and a relational database with transactions solves it directly. Constraints in the database act as a second line of defence if an AI-written service has a bug. Full-text search over title and description with an index is enough for 1,000 Listings and stays inside the 2-second limit with a large margin, so we do not need a separate search engine.

## Consequences

* **Good:** One transaction can cover balance change + Deal state + Listing status (ADR-003).
* **Good:** No extra search or queue infrastructure to run.
* **Bad:** No cross-module SQL joins. A module that needs data from another module calls its interface, which can cost an extra query. At our scale that is fine.
* **Bad:** We must keep the “own your tables” rule by discipline (`AGENTS.md` rule D-3) and the import test (X-1).
* **Bad:** Photos on the local disk mean the app is tied to one machine; acceptable for a course project, and the storage interface keeps the door open.
