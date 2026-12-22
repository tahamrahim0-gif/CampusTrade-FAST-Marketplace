# ADR-004: Time-based transitions – periodic scheduler plus check-on-access, with an injected clock

* **Status:** Accepted
* **Date:** 9 November 2026
* **Revised:** 15 November 2026 (check-on-access extended to every Listing action; referred Deals)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

Several behaviours happen because time passes, not because a user clicks: Listing expiry after 14 days (FR-05), the Reminder (FR-06), the Buyer’s warning 1 day before Auto-release (BR-25), and Auto-release itself at exactly 7 × 24 hours (FR-10, BR-24). CR-2 made the 7-day boundary precise: a Dispute at or after the Auto-release time must be refused even if nothing has run yet. If the result depended on when a background job happened to run, the same click could give different answers.

**Drivers:** BR-24, FR-05, FR-10, BR-17, BR-25, NFR-04 (reliability), testability of boundary cases (AC-05d, AC-11c, AC-11d).

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Periodic job only (for example every minute)** | Simple | Up to a minute of wrong state. A Dispute 30 seconds after the deadline could be accepted just because the job did not run. |
| **B. Check-on-access only (no job)** | Always exact for what the user looks at | Nothing happens if nobody opens the page; Reminder and Auto-release emails would never go out. |
| **C. One timer per Listing/Deal in memory** | Precise | Lost on restart (NFR-04 (reliability)). |
| **D. Periodic scheduler + the same rule checked at the start of every action on that Listing/Deal** | Exact outcomes and still works when nobody is online; restart-safe because the due time is stored in the database | Same rule is called from two places, so it must live in one function. |

## Decision

Each module that has time-based rules owns them: `Listings` owns expiry and Reminder; `Escrow` owns Auto-release and the Buyer warning.

The due times are stored (`expires_at`, `auto_release_at`) and compared with the current time from a `Clock` in the Shared kernel. Code never reads the time from anywhere else (no `datetime.now()`, `timezone.now()`, `auto_now` fields or SQL `now()` in business logic).

The `Scheduler` module runs periodic jobs (about once a minute) that ask the owning modules to apply anything that is due. It contains no business rules itself.

Before any Deal action (confirm, Decline, Dispute, Admin decision) `Escrow` first applies Auto-release if it is due (`auto_release_if_due`). Before any Listing action (purchase, edit, withdraw, Mark Sold, Renew, Relist) `Listings` first applies expiry if it is due (`expire_if_due`). Search additionally ignores Listings whose `expires_at` has passed (ADR-002). Expiry never applies to a Listing In Hold (BR-07).

A Deal that is open-Dispute or referred to an Admin (ADR-003) is never Auto-released and gets no Buyer warning.

All jobs are idempotent: running them twice, or after a restart, changes nothing the second time.

Boundary: a Dispute received at now ≥ `auto_release_at` is refused and the Deal is Released; now < `auto_release_at` is accepted.

## Rationale

D makes the PRD boundary true no matter when the job runs, and the injected `Clock` lets tests say “one second before” and “exactly at” without waiting seven days.

## Consequences

* **Good:** AC-11c and AC-11d are deterministic tests.
* **Good:** Server restarts do not lose any scheduled work.
* **Bad:** Every Deal and Listing action starts with an extra check. Cheap, but easy for an AI agent to forget; `AGENTS.md` rule T-2 says it must not be skipped.
* **Bad:** The `Scheduler` adds one more process or thread to run in deployment.
