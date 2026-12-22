# CampusTrade – Architecture

* **Version:** 1.1 (Deliverable 3, after AI validation and team review)
* **Date:** 15 November 2026 (first version 9 November 2026; see the change list at the end)
* **Source requirements:** `PRD.md` v1.1
* **Group:** Taham Rahim, Abdullah Samra, M. Attique – SE C

> This file explains the architecture and why we chose it. The instructions the AI coding agent must follow are in `AGENTS.md`. Individual decisions are in `adr/`.

## 1. System overview

CampusTrade is a website where FAST students post used items, search for items that are still available, and buy them through a simulated escrow. Listings expire after 14 days unless renewed. Users pay with a simulated balance; no real money moves (C-02). An Admin handles Reports and Disputes. Email is the only notification channel and the only external service.

The system is one deployable application (a modular monolith, ADR-001) built with Python/Django and server-rendered pages, one PostgreSQL database (ADR-002), a folder for photos, and an SMTP email service.

## 2. Architectural goals

* A Deal change is atomic: Deal state, balances and Listing status change together or not at all (NFR-04, reliability part).
* Time-based outcomes are exact and testable, especially the 7-day Auto-release boundary (BR-24).
* Only Active Listings are searchable and search is fast (BR-09, NFR-03).
* Access rules cannot be bypassed from any entry point (NFR-01).
* Small enough for three students in one semester, with boundaries clear enough for an AI agent to respect and for a test to check (C-04).

## 3. Architecture Significant Requirements (ASRs)

We did not treat every requirement as architectural. These are the ones that forced a decision.

| # | Source requirement | Why it is architecturally significant | Concern created | Decision |
| :--- | :--- | :--- | :--- | :--- |
| **ASR-1** | NFR-04 (reliability), AC-NFR04a, BR-21 | A Deal change touches balances, Deal state and Listing status, and must never be half-applied, including on restart. | Transaction boundary across modules; where the state machine lives; locking. | ADR-001, ADR-002, ADR-003 |
| **ASR-2** | FR-10, FR-11, BR-24, BR-25, AC-11c, AC-11d | The result of a Dispute click depends on the time relative to Auto-release, to the second. | Deterministic time handling; background work must not decide outcomes. | ADR-004 |
| **ASR-3** | FR-05, BR-07, BR-23, AC-05c, AC-05d | Expiry pauses during a Hold and resumes (min 3 days) after a Refund; needs a stored Remaining period. | Which module owns expiry; data to store at Hold start. | ADR-003, ADR-004 |
| **ASR-4** | C-02, FR-15, BR-20, BR-21 | Money is simulated but must still balance; no payment service may be used. | Internal ledger inside Escrow; no outside dependency. | ADR-003 |
| **ASR-5** | NFR-01, BR-12, BR-14, BR-18, FR-13 | Role and ownership checks must hold for every caller (web, scheduler, Admin). | Single authorization point; session model; ban takes effect at once. | ADR-005 |
| **ASR-6** | NFR-03, FR-04, BR-09 | Keyword search over title, description, Category within 2 s for 1,000 Listings; only Active. | Index and full-text search in the database; Search must read Listing status, expiry and hiding itself. | ADR-002 |
| **ASR-7** | FR-14 (including its email-failure edge case), BR-13 | Emails must match committed changes, and mail failure must not break the action. | Outbox pattern; Notifications boundary. | ADR-006 |
| **ASR-8** | C-01, NFR-04 (compatibility), C-04 | Website for Chrome and Safari on phone and desktop, built by 3 people. | Server-rendered, responsive pages; no SPA or separate API. | ADR-001 |
| **ASR-9** | C-03, BR-01 | No dependency on FAST systems, WhatsApp or Facebook; FAST email only. | Own account system; email-link verification; accepted domains are configuration. | ADR-005 |
| **ASR-10** | FR-13, BR-19, D30 | A ban reaches three modules (Accounts, Listings, Escrow) without any of them depending on the wrong one. | Where “hidden by moderation” lives; how Deals of a banned Seller reach an Admin. | ADR-003, ADR-007 |

> **Requirements we looked at and decided are not architectural:** NFR-02 (usability, a UI and testing matter), BR-03 photo limits (validation), Category and Condition lists (data), FR-12 Report content (ordinary feature).

## 4. Architectural style and rationale

**Modular monolith, server-rendered, Python/Django + PostgreSQL.** One application, split into modules with their own data and public interfaces. We rejected microservices (a Deal would span services, breaking NFR-04), a single-layer MVC app (no boundaries, drifts), and an SPA + API (extra codebase for a mobile app that is a non-goal). Django was chosen over Flask and Express because it already provides transactions with row locking, sessions, templates and migrations. Details and trade-offs in ADR-001.

## 5. Major components

![CampusTrade architecture diagram](architecture-diagram.svg)

*(Diagram source: `architecture-diagram.dot`; rendered files `architecture-diagram.svg` and `architecture-diagram.png`. Solid arrows: allowed calls. Dashed purple arrows: ports. Dotted: data stores.)*

| Component | Responsibility | Owns (data) | Must not |
| :--- | :--- | :--- | :--- |
| **Web layer** | Pages, forms, session check, input validation, showing errors. Calls module interfaces. | nothing | contain business rules or touch tables |
| **Accounts** | Register, verify email, login/logout, password reset, roles, suspended/banned status, session invalidation. Implements `EmailAddressProvider`. After verification it calls the `UserVerifiedListener` port (implemented by Escrow) inside the same transaction. | users, sessions, verification and reset tokens | know about Listings or Deals |
| **Listings** | Listing data and photos, Listing status (Active, In Hold, Expired, Sold, Withdrawn, Removed), expiry, Remaining period, Reminder rule, Renew, Relist, edit/withdraw rules, the *hidden-by-moderation* flag, Search (read-only query over visible Active Listings). | listings, photo records, Remaining-period field, hidden flag | know about balances or Deal states beyond the calls Escrow makes; import Accounts or Escrow |
| **Messaging** | Message threads tied to a Listing; banned Users cannot send. | threads, messages | change Listings or Deals |
| **Escrow** | Simulated balance (available/held) in a wallet per User, wallet creation on verification (via the `UserVerifiedListener` port), test funds, ledger, Deal state machine (Hold → Released/Refunded), Decline, Dispute, Admin decision, Auto-release, Buyer warning rule, “referred to Admin” flag for Deals of a banned Seller. | wallets, ledger entries, deals, disputes | decide expiry rules (asks Listings), send email directly |
| **Moderation** | Reports; Admin actions: review, remove Listing, suspend/ban User, hide or unhide a banned User’s Listings (via Listings), refer that User’s Deals to an Admin (via Escrow), resolve Deals (by calling Escrow). | reports, moderation log | change balances or Deal states itself |
| **Notifications** | Outbox of emails, templates, sending with retry, failure recording. Owns the `EmailAddressProvider` port. | outbox | import any module; be called “after commit” by others (it is called inside their transaction) |
| **Scheduler** | Periodic jobs only: asks Listings to expire/remind, Escrow to auto-release/warn, Notifications to send. Acts as the `SYSTEM` actor. | nothing | contain rules, or call modules’ internals |
| **Config** | Django settings, URLs and startup wiring only: connects ports (`EmailAddressProvider`, `UserVerifiedListener`) to their implementations and sets the `Clock`. Startup fails if a port is not connected (ADR-007). | nothing | contain business logic, or be imported by any module |
| **Shared kernel** | Clock, Money (whole PKR), id types, `Actor` and `SYSTEM`, error types, generic access-policy helper (is Admin, is owner, is signed in). | nothing | contain domain logic of any module |

## 6. Interfaces and interactions

Dependencies go in one direction only. An arrow (→) means “may call the public interface of”.

```text
Web           -> Accounts, Listings, Messaging, Escrow, Moderation
Scheduler     -> Listings, Escrow, Notifications
Moderation    -> Accounts, Listings, Escrow, Notifications
Escrow        -> Listings, Accounts (status check; implements Accounts' UserVerifiedListener port), Notifications
Messaging     -> Listings (read), Accounts (read), Notifications
Listings      -> Notifications
Accounts      -> Notifications
Notifications -> (EmailAddressProvider port, implemented by Accounts)
Config        -> wires all modules' ports at startup (no module imports Config)
everyone      -> Shared kernel
```

* **Not allowed:** `Listings` → `Escrow`, `Listings` → `Accounts`, `Accounts` → `Listings`, `Accounts` → `Escrow`, `Notifications` → any module directly, any module → `config`, any module → another module’s tables or internals.
* This list is checked by an automated import test (rule X-1 in `AGENTS.md`).

### Key interface calls

*(Names are indicative; the agent may refine them without changing the meaning.)*

| Called module | Operation | Used by | Meaning |
| :--- | :--- | :--- | :--- |
| **Listings** | `mark_in_hold(listing_id)`, `mark_sold(listing_id)` (only on Release, BR-10), `return_to_active(listing_id)` | Escrow | Listing status changes caused by Deals. `Listings` computes and stores the Remaining period itself and applies the BR-23 arithmetic (refund time + max(Remaining, 3 days)); Escrow passes only the id. `mark_in_hold` is an atomic “only if Active and visible”. |
| **Listings** | `create`, `edit`, `withdraw`, `renew`, `relist`, `search`, `get_details` | Web | Seller and User operations (FR-02 to FR-06); each takes the acting `Actor`. |
| **Listings** | `mark_sold_by_seller(listing_id, actor)` | Web | The Seller’s own Mark Sold (FR-07). Refused while the Listing is In Hold. |
| **Listings** | `remove_listing(listing_id, actor)` | Moderation | Admin removal (FR-13). Refused while the Listing is In Hold (assumption AA-3). |
| **Listings** | `set_seller_hidden(seller_id, hidden, actor)` | Moderation | Sets or clears the hidden-by-moderation flag on all of a Seller’s Listings (BR-19). |
| **Listings** | `expire_if_due(listing_id)` / `expire_due_listings()` / `send_due_reminders()` | every Listing action; Scheduler | Applies expiry and Reminder (ADR-004). |
| **Escrow** | `start_deal`, `confirm_receipt`, `decline_deal`, `raise_dispute`, `decide_deal`, `auto_release_if_due`, `warn_buyers_due()` | Web, Moderation, Scheduler | Every state change is a single transaction (ADR-003). |
| **Escrow** | `refer_seller_deals_to_admin(seller_id, actor)` | Moderation | Marks the banned Seller’s Deals in Hold as referred to Admin (BR-19); no new Deal state. |
| **Escrow** | `add_test_funds(user_id, amount)`, `get_balance(user_id)`, `list_open_disputes()`, `list_referred_deals()` | Web, Moderation | FR-15 and the Admin queues. Read calls never write (D-8). |
| **Accounts** | `ban_user`, `suspend_user`, `is_active(user_id)` | Moderation, Escrow | Status of a User. |
| **Escrow** | `UserVerifiedListener.on_user_verified(user_id)` (port defined by Accounts) | Accounts, wired in `config` | Creates the User’s wallet (PKR 100,000) inside the verification transaction (ADR-003). |
| **Notifications** | `enqueue(recipient_user_id, kind, data)` | all | Writes to the outbox in the caller’s transaction. |

### State summaries

> **Deal (PRD §13):** `Hold` → `Released` | `Refunded`. A Dispute or an Admin referral is a flag on a Deal in Hold, not a state.
>
> After Refund the new expiry is refund time + max(Remaining period, 3 days). A Dispute is accepted only if now < `auto_release_at`.

**Listing status – allowed transitions (all inside `Listings`; any other transition is an error):**

| From | To | Trigger | Caller |
| :--- | :--- | :--- | :--- |
| Active | In Hold | Deal started | Escrow |
| In Hold | Sold | Deal Released | Escrow |
| In Hold | Active | Deal Refunded (Decline or Admin); expiry per BR-23. If the hidden flag is set the Listing stays out of search. | Escrow |
| Active | Expired | 14 days passed (not while In Hold) | Listings (expiry) |
| Expired | Active | Seller Relists | Web |
| Active | Active | Seller Renews (new 14 days) | Web |
| Active | Sold | Seller marks Sold | Web |
| Active | Withdrawn | Seller withdraws (not In Hold) | Web |
| Active, Expired | Removed | Admin removes | Moderation |
| Sold, Withdrawn, Removed | – | final | – |

A Listing is **Active in the PRD sense** (searchable and buyable) only if its status is Active, its hidden-by-moderation flag is not set, and its `expires_at` is later than the `Clock` time.

## 7. External systems

| System | Boundary |
| :--- | :--- |
| **Email service (SMTP)** | Only `Notifications` talks to it. Failure is recorded, never blocks a business action. |
| **Browser** | Chrome and Safari, phone and desktop sizes. |
| **Nothing else** | No payment gateway, no FAST system, no WhatsApp/Facebook, no paid service (C-02, C-03). |

## 8. Data responsibilities

* PostgreSQL is the single system of record. Each table belongs to one module (ADR-002).
* Money is whole PKR integers. Balances cannot be negative (database constraint). Every movement has a ledger entry. One wallet per User (unique constraint).
* Times are stored in UTC. Due times (`expires_at`, `auto_release_at`) are stored, not recomputed.
* Photos are files behind a storage interface; the database keeps only references.
* Passwords are hashed. Verification and reset tokens are single-use and expire.
* Modules refer to each other’s data only by id.

## 9. Architectural constraints

* No module reads or writes another module’s tables.
* No business rule in the Web layer or Scheduler.
* Only `Escrow` changes balances or Deal state. Only `Listings` changes Listing status, expiry and the hidden flag.
* Every Deal operation is one transaction that includes the Listing status change and the queued emails.
* Time comes from the `Clock`; code never reads the system time directly.
* Callbacks between modules go through a port owned by the module that needs the callback, wired only in `config` (ADR-003, ADR-006, ADR-007).
* Authorization is enforced in service functions with an `Actor`, not only in views (ADR-005).
* No real payment or new external service (C-02, C-03).
* New frameworks, databases, external services or ports need human approval as a new ADR.

## 10. Quality scenarios (how the architecture answers the ASRs)

| Scenario | How it is handled |
| :--- | :--- |
| **Server restarts while a Buyer confirms receipt** | One transaction: either `Released` + `Sold` + balances + email row, or nothing (ADR-003, ADR-006). |
| **Dispute at exactly 7 × 24 h after Hold start** | `auto_release_if_due` runs first; now ≥ `auto_release_at` → Deal `Released`, Dispute refused (ADR-004). |
| **Refund of a Listing that had 1 day left** | `return_to_active` sets expiry to refund time + 3 days (ADR-003). |
| **Two Buyers press “buy” at the same moment** | `mark_in_hold` succeeds for one only; the other is refused and sees “no longer available” (ADR-003). |
| **Mail server is down during Decline** | Decline commits; the outbox row stays pending and is retried (ADR-006). |
| **Visitor or non-Admin calls an Admin action from the scheduler or a crafted request** | Service layer refuses (ADR-005). |
| **Admin bans a Seller who has a Deal in Hold** | Accounts bans and ends sessions; Listings hides all of the Seller’s Listings; Escrow marks the Deals referred to Admin; an Admin decides (ADR-003). |

## 11. Related decisions

* [ADR-001: Architecture style and stack](adr/ADR-001-architecture-style.md)
* [ADR-002: Data persistence](adr/ADR-002-data-persistence.md)
* [ADR-003: Escrow and transaction boundary](adr/ADR-003-escrow-and-transaction-boundary.md)
* [ADR-004: Time-based transitions](adr/ADR-004-time-based-transitions.md)
* [ADR-005: Authentication and authorization boundary](adr/ADR-005-authentication-and-authorization-boundary.md)
* [ADR-006: Notification outbox](adr/ADR-006-notification-outbox.md)
* [ADR-007: Module ports and composition root](adr/ADR-007-module-ports-and-composition-root.md)

## 12. Known gaps and architecture assumptions

**PRD open questions:** `OQ-01`, `OQ-06`, `OQ-07`, `OQ-12`, `OQ-15`, `OQ-17` are still open; none changes the module structure.

**Architecture assumptions.** The PRD is silent on these points. We chose the smallest behaviour that breaks no rule. The PRD is not changed; if the client answers differently, only the named ADR and rule change.

| ID | Assumption | Where |
| :--- | :--- | :--- |
| **AA-1** | “Hidden because the Seller is banned or suspended” is a visibility flag in `Listings`, not a new Listing status. A Listing with the flag set is not Active in the PRD sense (BR-19, D30). Reinstatement (OQ-15) simply clears the flag. | ADR-003 |
| **AA-2** | A Deal in Hold that is referred to an Admin because its Seller was banned is treated like a Deal with an open Dispute: no Auto-release, no Buyer warning, no Decline, until an Admin decides (BR-19 says an Admin decides it). | ADR-003, ADR-004 |
| **AA-3** | An Admin cannot remove a Listing while it is In Hold; the Admin decides the Deal first. This keeps `return_to_active` from reviving a Removed Listing. | Listing table above |
| **AA-4** | Admin accounts have no wallet (they are created by the team and never go through email verification). | ADR-003 |

**Other notes**

* NFR-04 in the PRD contains two requirements (reliability and browser compatibility). This file names the part each time; the PRD should split it in its next version.
* The decisions `D23–D30` in PRD §13 were confirmed by the client and TA on 10 November 2026 (approved with no modifications).

## 13. Change list

| Version | Date | Change |
| :--- | :--- | :--- |
| 1.0 | 9 Nov 2026 | First version. |
| 1.0 → 1.1 | 14 Nov 2026 | After the first AI validation run: wallet creation through `UserVerifiedListener` (ADR-003), `config` limited to wiring (ADR-007), `mark_sold` / `mark_sold_by_seller` split, open-question handling in `AGENTS.md`. |
| 1.1 | 15 Nov 2026 | After team review: diagram embedded, ASR-10, Listing transition table, Remaining period owned by Listings, locking rules, banned-Seller flow, test funds, `Actor`/`SYSTEM`, ADR links, assumptions AA-1 to AA-4. |


## D4 implementation update (S11, 2026-11-29, ADR-009)

* `messaging`: Thread (Listing, Buyer, Seller ids) and Message; `MessagingService` uses `listings.api` for visibility and the notification outbox for new-message emails.
* `moderation`: Report; `ModerationService` lets Users report Listings and Admins remove Listings, dismiss Reports, suspend, ban and reinstate Users through `accounts.api`.
* `escrow`: Dispute (one per Deal) plus `admin_decide`, `run_auto_release` and `send_release_warnings` inside the same `transaction.atomic` and row-lock rules as Hold, Release and Refund (ADR-003).
* `listings`: Relist, expiry Reminder (2 days before), Admin removal.
* `scheduler` job order per run: send outbox emails, expire Listings, send Reminders, send day-6 warnings, Auto-release. All jobs are idempotent.
