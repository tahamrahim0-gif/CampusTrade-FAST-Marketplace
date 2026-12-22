# ADR-008: D4 scope reduction

* **Status:** Superseded by ADR-009 on 2026-11-29 (all cut items were built in S11). Kept for history.
* **Date:** 2026-11-27
* **Deciders:** Taham Rahim, Muhammad Abdullah Samra, Muhammad Atique

## Context

On 27 November the code stood at S1b (login and reset). Plan v01 Section 9 set cut rules for running short of time. The course brief says commitments that are not delivered lose marks, so a half-finished slice costs more than a slice that is openly cut.

## Decision

Built fully: S2 Listings, S3 Search, S5 Buy/Release, S4-lite (expiry job, Mark Sold, Renew), S6a-lite (Seller Decline -> Refund), S10 UI refresh, and BR-19 hiding of suspended or banned Sellers' Listings from search and Listing pages.

Not built, and marked "Deferred, see ADR-008" in the PRD:

| # | Not built | Requirement | Slice |
| :--- | :--- | :--- | :--- |
| 1 | Messaging between Buyer and Seller | FR-08 | S8 |
| 2 | Disputes and Admin decision to Release or Refund | FR-11, BR-17, BR-24 | S6b |
| 3 | Reports on Listings | FR-12 | S7 |
| 4 | Admin screens to review Reports, remove Listings, suspend or ban Users | FR-13 (UI) | S7 |
| 5 | Auto-release 7 days after Hold, and the day-6 warning email | FR-10 (automatic part), BR-25 | S6a full |
| 6 | Expiry reminder email and Relist of an Expired Listing | FR-06 (reminder and Relist parts; Renew is built) | S4 full |
| 7 | "Dispute open" check on Seller Decline | FR-16 / BR-22 (that check only) | S6b |

Built in part, so the PRD notes say which part:

* **FR-06:** Renew is built; the reminder email and Relist are not.
* **FR-10:** Buyer confirm-receipt Release is built; Auto-release and the warning email are not.
* **FR-16:** Decline with a required reason, Refund and the BR-23 expiry are built; the Dispute check has nothing to check until Disputes exist.
* **FR-13:** Suspend and ban exist in the service layer (S1b) and block login; there is no Admin screen for them.

## Alternatives considered

1. **Keep every slice and finish them partly.** Rejected: many half-working features and weak tests.
2. **Cut the money flow (S5, S6a) instead of moderation.** Rejected: escrow Hold/Release/Refund is the core of the product and the main concurrency and correctness story.

## Consequences

* Deals end only by Buyer confirmation or Seller Decline.
* When Disputes are added (S6b), Decline must also refuse while a Dispute is open.
* `scheduler/jobs.py` keeps hooks for the cut time-based jobs.
