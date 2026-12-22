# ADR-003: Simulated Escrow as an internal ledger, with one transaction per Deal change

* **Status:** Accepted. The rules it implements (PRD v1.1, D23–D30) were confirmed by the client (Shehryar Atif) and the TA on 10 November 2026, approved with no modifications.
* **Date:** 9 November 2026
* **Revised:** 14 November 2026 (wallet creation on verification, added after the first AI validation run) and 15 November 2026 (Remaining period ownership, locking, test funds, banned-Seller handling)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

The TA asked us to finish the simulated purchase flow (CR-1) and the refund/expiry and Dispute boundary rules (CR-2). The PRD now says: every User has a simulated balance (BR-20); starting a Deal moves the price from available to held (BR-21); a Seller can Decline (BR-22); a Refund resumes the remaining expiry with a minimum of 3 days (BR-23); a Dispute is only accepted before the Auto-release time (BR-24). All of these change the Deal, the balances and the Listing status together, and NFR-04 (reliability) says they must be all-or-nothing. C-02 forbids any real payment service.

**Drivers:** NFR-04 (reliability), BR-21, BR-22, BR-23, BR-24, C-02, FR-09 to FR-11, FR-15, FR-16, FR-13/BR-19.

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Deal status flag only (no balances)** | Simplest | Cannot show “not enough balance”; Release/Refund move nothing; CR-1 asks us to decide how a Buyer funds a Hold. |
| **B. Mock external payment gateway** | Looks realistic | Breaks C-02 in spirit; extra component that can fail; no value. |
| **C. Listings owns the Deal status, Escrow only owns balances** | Listing module “knows” its state | The Deal state and balances would be changed in two modules and could disagree. |
| **D. Events between modules, eventual consistency** | Loose coupling | A crash between two steps leaves a Hold without a Listing change. Violates NFR-04 (reliability). |
| **E. Escrow module owns balances, Deals and Disputes; it calls Listings’ public interface inside the same database transaction** | Single source of truth for money; atomic; easy to test | Escrow depends on Listings (one direction only). |

## Decision

The `Escrow` module owns the simulated balance (available, held) in one **wallet** record per User (“wallet” is our technical name for the PRD’s *Simulated balance*), the ledger, the Deal state machine (`Hold` → `Released` or `Refunded`), Decline, and Dispute. Nobody else changes these.

**One transaction per operation.** Every Deal operation (`start_deal`, `confirm_receipt`, `decline_deal`, `raise_dispute`, `decide_deal`, `auto_release_if_due`, `refer_seller_deals_to_admin`) is one use-case function in `Escrow` that runs in one database transaction. Inside it `Escrow` calls `Listings`’ interface (`mark_in_hold`, `mark_sold`, `return_to_active`) and then asks `Notifications` to queue emails (ADR-006). If any step fails, everything is rolled back. `add_test_funds` (FR-15) is also an `Escrow` operation with its own ledger entry (reason “test funds”).

**Locking.**
* Existing Deal: the Deal row is locked (or checked with a version number) before changes, so a Buyer, a Seller, an Admin and the scheduler cannot all win.
* `start_deal`: no Deal row exists yet, so the contention is on the Listing and on the wallets. `Listings.mark_in_hold` must be an atomic “change status to In Hold only if it is currently Active and not hidden” (row lock or conditional update) and must raise if it is not; the second Buyer then sees the Listing as no longer available (BR-16). `Escrow` locks the wallets it changes (Buyer; also Seller on Release) in ascending User-id order to avoid deadlocks. The database constraint “balance ≥ 0” is the last line of defence.

**Remaining period and expiry (BR-07, BR-23).** `Listings` owns them completely. `mark_in_hold(listing_id)` makes `Listings` compute and store the Remaining period itself. `return_to_active(listing_id)` makes `Listings` set `expires_at = refund time + max(Remaining period, 3 days)`. `Escrow` passes only the Listing id and never sees, stores or calculates the Remaining period. `return_to_active` is valid only for a Listing that is In Hold.

**Banned or suspended Seller (BR-19, FR-13).**
* Hiding: `Listings` keeps a *hidden-by-moderation* flag per Listing (a visibility flag, not a Listing status). `Moderation` sets or clears it for all Listings of a Seller through `Listings`’ interface when it bans or suspends. A Listing is “Active” in the PRD sense only if its status is Active **and** the flag is not set. So after a Refund `return_to_active` sets the status back, but the Listing stays hidden and cannot be bought (D30). `Listings` does not need to know about Accounts.
* Deals in Hold: `Moderation` calls `Escrow.refer_seller_deals_to_admin(seller_id)`. Escrow marks each of that Seller’s Deals in Hold as *referred to Admin* (a flag on the Deal, not a new Deal state). A referred Deal is treated like a Deal with an open Dispute: no Auto-release, no Buyer warning, no Decline. An Admin decides Release or Refund with `decide_deal`.

**Admin decision.** `decide_deal(deal_id, decision, actor)` is the only way an Admin settles a Deal, whether it has an open Dispute or was referred under BR-19. `Moderation` calls it and never touches balances or Deal rows.

**Ledger.** Every balance movement is also written as a ledger entry (from, to, amount, reason, Deal). The totals can be checked: no Deal creates or destroys money (BR-21). Test-fund top-ups are the only entries that add money and are recognisable by their reason.

The Deal states stay at three (`Hold`, `Released`, `Refunded`). “Declined” is a reason stored on a Refund, not a state.

**Wallet creation.** A new User’s wallet (PKR 100,000 available, 0 held; BR-20, FR-15, AC-15a) is created when the account is verified. `Accounts` defines a small port `UserVerifiedListener` (in `accounts/ports`, exported through `accounts/api`). `Escrow` implements it and creates the wallet. The `config` package wires the two together at startup (ADR-007). `Accounts` never imports `Escrow`. The wallet is created inside the same transaction as the verification, so a verified account without a wallet cannot exist. `Escrow` never creates a wallet lazily on a read call, and each User has at most one wallet (unique constraint on the User id). Admin accounts are created by the team through a management step, are never “verified” by email, and therefore get no wallet (assumption AA-4 in `architecture.md`).

Options considered for wallet creation:

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Escrow creates the wallet lazily on first access** | No new port | A read call writes data; two first calls can race; the “total of all balances” check misses Users without a wallet; balance does not exist at verification as AC-15a says. |
| **B. Port `UserVerifiedListener`, implemented by Escrow, called by Accounts inside the verification transaction** | Atomic with verification; keeps `Accounts` → `Escrow` import forbidden; same pattern as `EmailAddressProvider` (ADR-006, ADR-007) | One more port to wire in `config`. |
| **C. Web layer calls Accounts and then Escrow** | Simple | Two transactions (a crash leaves a verified User without a wallet); puts a rule in the Web layer. |

Selected: **B**.

## Rationale

Option E is the only one that satisfies NFR-04 (reliability) without distributed machinery, and it keeps the rule “who may change a Deal” in a single module. The ledger entries make the boundary tests simple to write (compare balances before and after).

## Consequences

* **Good:** Normal and failure cases of CR-1 and CR-2 can be tested without a browser. We checked the rules beforehand in `demo/deal_lifecycle_demo.py` (8 cases, 30 checks, output in `demo/demo_output.txt`).
* **Good:** C-02 is satisfied by design; nothing in the code talks to a payment provider.
* **Good:** The balance exists exactly when AC-15a says it does, and the “total of all balances” check holds.
* **Good:** The Remaining-period arithmetic has one owner (`Listings`).
* **Bad:** `Escrow` → `Listings` is a one-way dependency that must never be reversed (`Listings` may not import `Escrow`). `Listings` learns about a Hold only through calls from `Escrow`.
* **Bad:** One more port to wire in `config`, the same pattern as `EmailAddressProvider`.
* **Bad:** If the client later wants real payment, the ledger is a good start but the module will need rework.
* **Open:** `OQ-17` (what happens to a Dispute that no Admin decides) is not solved here. Assumptions about banned-Seller handling are listed in `architecture.md` §12.
