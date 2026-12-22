# ADR-009: Restore the full D4 scope (S11)

* **Status:** Accepted
* **Date:** 2026-11-29
* **Deciders:** Taham Rahim, Muhammad Abdullah Samra, Muhammad Atique
* **Supersedes:** ADR-008 (D4 scope reduction)

## Context

ADR-008 cut messaging, Disputes, Reports, Admin moderation screens, Auto-release with its warning, and the expiry Reminder and Relist, because time was short. The stakeholders then asked for these features to be built, and the core money flow (S5, S6a) was already accepted and tested, so the risk that ADR-008 guarded against was gone.

## Decision

Build all cut items as slice S11 on a copy of the accepted product (`s11-full-scope/`), keeping every existing test green:

* **messaging** module: one Thread per (Listing, Buyer); Messages up to 1,000 characters; closed when the Listing is Sold or Removed (OQ-12 default); recipient emailed (FR-08, FR-14).
* **moderation** module: Reports with a reason, one open Report per User per Listing; Admin removes the Listing or dismisses; reporter emailed with the outcome; Admin suspend, ban, reinstate by email (FR-12, FR-13, FR-14).
* **escrow**: Dispute (one per Deal) raised by Buyer or Seller strictly before `auto_release_at`; at or after that time the Deal is Released instead (BR-24). Open Dispute blocks Decline, confirm-receipt and Auto-release (BR-17, BR-22). Admin decides Release or Refund for Disputed Deals and for Deals of suspended or banned Users (AC-13c). Scheduler jobs: day-6 warning email (BR-25) and Auto-release (FR-10), both idempotent.
* **listings**: expiry Reminder 2 days before `expires_at` (OQ-07 default), once per period; Relist of an Expired Listing; Admin removal (refused while In Hold).

Module rules stay as in ADR-007: `messaging` and `moderation` reach Listings only through `listings.api`; `scheduler` reaches accounts only through factory functions in `escrow.api` and `listings.api`.

## Alternatives considered

1. **Keep ADR-008 and submit the reduced scope.** Rejected by the stakeholders.
2. **Put Disputes in the moderation module.** Rejected: a Dispute changes money, so it must live inside the escrow transaction boundary (ADR-003).

## Consequences

* Every FR in the PRD now has an implementation and tests (117 tests).
* The admin page is now a working moderation queue.
* OQ-17 (open Dispute with no Admin decision) still follows BR-26: no time limit.