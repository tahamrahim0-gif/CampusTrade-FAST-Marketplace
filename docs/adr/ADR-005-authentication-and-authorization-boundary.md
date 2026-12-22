# ADR-005: Authentication and authorization boundary – sessions, one access policy, rules enforced in the service layer

* **Status:** Accepted
* **Date:** 9 November 2026
* **Revised:** 15 November 2026 (acting-user type and system caller defined; scope of the access-policy helper clarified)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

Only FAST students may use the site (BR-01), guests cannot see anything except registration, verification, login and password reset (BR-14, NFR-01), users may change only their own Listings, and Admin functions must be refused to everyone else (BR-12, BR-18, NFR-01). Suspended or banned Users cannot log in (FR-01, FR-13). C-03 says the system must not depend on FAST systems, so we cannot use FAST single sign-on.

**Drivers:** NFR-01, BR-01, BR-12, BR-14, BR-18, C-03, FR-13.

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Sign-in with FAST/Google account (OAuth)** | No passwords to store | Depends on a system we do not control (C-03). |
| **B. Token (JWT) based API** | Good for SPAs and mobile | Our pages are server-rendered (ADR-001); revoking a banned user’s token is harder. |
| **C. Server-side sessions, password + emailed verification link** | Simple; a ban takes effect at once; matches FR-01 | Needs session storage in the database. |
| **D. Check permissions only in the web layer** | Easy | A second entry point (scheduler, another module) could bypass it. |

## Decision

`Accounts` uses server-side sessions with hashed passwords, an emailed verification link and an emailed reset link.

Every request except the four public pages goes through one check “is there a valid, active, verified session?” (BR-14).

**Authorization lives in the service layer.** Every module service function that changes data receives an `Actor` (defined in the Shared kernel: user id and role, nothing else). The Shared kernel also holds a small access-policy helper with *generic* checks only: “is Admin”, “is the owner of this id”, “is a signed-in User”. Rules that are specific to a module (for example “only the Seller may Decline”) are written in the owning module, using the helper. The web layer may hide buttons, but the service layer refuses the action regardless.

**Non-web callers.** The `Scheduler` and internal calls act as a built-in `SYSTEM` actor. Only operations that are meant to be time-driven (for example `auto_release_if_due`, `expire_due_listings`, sending the outbox) accept `SYSTEM`; every user-facing operation refuses it.

The role (User or Admin) is a property of the account. Admin accounts are created only through a command-line/management step by the development team (BR-18); there is no Admin sign-up page.

Suspending or banning is a status in `Accounts`. `Moderation` requests it through `Accounts`’ interface; `Accounts` invalidates that User’s sessions.

## Rationale

Rules enforced in the services protect us from an AI agent that builds a nice page and forgets the check, and also cover non-web callers like the `Scheduler`. Sessions give immediate effect on bans, which FR-13 and AC-13b need. Keeping module-specific rules out of the Shared kernel keeps the kernel free of domain logic.

## Consequences

* **Good:** One place to review for NFR-01 and AC-03b, AC-11b, AC-13d.
* **Bad:** Every service function needs the acting user passed in. A few more parameters, but it makes forgotten checks visible.
* **Open:** Accepted FAST email domains (`OQ-01`) are a configuration value, not an architecture issue.
