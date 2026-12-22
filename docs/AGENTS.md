# AGENTS.md – Instructions for AI coding agents working on CampusTrade

> Read this file fully before writing or changing any code. It tells you what you must do and not do. `architecture.md` explains why. If this file and your own idea of a good design disagree, **this file wins over your idea**. If this file disagrees with another project document, follow section 2.

* **Version:** 1.1 (15 November 2026; changes after the AI validation run and team review are listed in `architecture.md` §13)

## 1. Product intent

CampusTrade is a FAST-students-only website to post used items, search only genuinely available items, and buy them with a simulated escrow. Listings expire after 14 days. There is no real money, no payment gateway, no FAST integration.

## 2. Source documents (in order of authority)

1. **`PRD.md` v1.1** – what the system must do. Do not add features that are not in it (see PRD §3 non-goals).
2. **`adr/ADR-*.md`** – decisions already made. Do not contradict them.
3. **`architecture.md`** – structure, modules, dependencies, assumptions AA-1 to AA-4.
4. **This file** – how to work.

Use the PRD’s terms exactly (*Listing*, *Deal*, *Hold*, *Release*, *Refund*, *Decline*, *Active*, *In Hold*…). Do not invent synonyms such as “order”, “post”, “frozen”, “inactive”. Two technical names are allowed because the architecture documents already use them: **wallet** (the stored record of a User’s *Simulated balance*) and **ledger** (the list of balance movements). In user-visible text always say “balance”.

## 3. Modules and what each one owns

`Accounts` · `Listings` (includes Search) · `Messaging` · `Escrow` · `Moderation` · `Notifications` · `Scheduler` · `Web layer` · `Shared kernel`, plus `config` (wiring only, see D-7).

Responsibilities and data ownership are in `architecture.md` §5. Keep them. Do not add a new module, merge two modules or move a responsibility without approval (section 7).

**Responsibilities you must preserve:**
* **Escrow** is the only code that changes balances or Deal state (including the “referred to Admin” flag).
* **Listings** is the only code that changes Listing status, expiry, the Remaining period or the hidden-by-moderation flag. The expiry after Refund (refund time + max(Remaining period, 3 days)) is calculated in Listings. Escrow passes only the Listing id.
* **Accounts** is the only code that changes a User’s status or sessions.
* **Notifications** is the only code that sends email.
* **Web layer** and **Scheduler** contain no business rules.

## 4. Dependency and interface rules

* **D-1:** Allowed dependency directions are exactly those in `architecture.md` §6. Anything else is forbidden. In particular `Listings` must not import `Escrow` or `Accounts`, `Accounts` must not import `Listings` or `Escrow`, and `Notifications` must not import any module (use the `EmailAddressProvider` port). Wallet creation on verification uses the `UserVerifiedListener` port (ADR-003, ADR-007).
* **D-2:** Modules talk only through their public interface file (`<module>/api`). Do not import another module’s models, queries or helpers.
* **D-3:** Only the owning module reads or writes its tables. No cross-module SQL joins or foreign-key access to another module’s tables except through ids.
* **D-4:** `Moderation` settles Deals only by calling `Escrow`’s `decide_deal`. It must not touch balances or Deal rows.
* **D-5:** Do not create circular dependencies. If you think you need one, stop and raise it (section 7).
* **D-6:** Cross-module callbacks use a port (a small interface in `<module>/ports`, exported through `<module>/api`) owned by the module that needs the callback, implemented by the other module and connected only in `config` (ADR-007). Do not import the implementing module. Startup must fail if a required port is not connected.
* **D-7:** `config` contains wiring only (settings, URLs, port and `Clock` setup). No business logic, and no module may import the `config` package. Reading Django’s `settings` object is allowed.
* **D-8:** Wallets are created on verification through the `UserVerifiedListener` port, not lazily on read, and a read call never writes data.
* **D-9:** Do not add repository, selector, service-locator or “manager” layers. Queries live in the owning module’s private code.

## 5. Behaviour rules that are easy to get wrong

* **T-1 Time:** Never read the clock directly. Use the `Clock` from the Shared kernel so tests can set the time. This also forbids `datetime.now()`, `timezone.now()`, `auto_now` / `auto_now_add` fields and SQL `now()` defaults in business logic.
* **T-2 Check before act:** Every Deal action (confirm, Decline, Dispute, Admin decision) first calls `auto_release_if_due`. Every Listing action (purchase, edit, withdraw, Mark Sold, Renew, Relist) first calls `expire_if_due`. Search also ignores Listings whose `expires_at` has passed. Do not skip this.
* **T-3 Boundary:** A Dispute is accepted only when now < `auto_release_at` (Hold start + exactly 7 × 24 h). At or after it, refuse and the Deal is Released – even if the scheduler has not run.
* **T-4 Idempotent jobs:** Scheduler jobs must be safe to run twice or after a restart.
* **E-1 Atomic Deal changes:** Each Deal operation is one database transaction covering balances + ledger + Deal state + Listing status + outbox email rows. If any part fails, roll back everything.
* **E-2 Lock:** Lock the Deal (or use a version check) before changing an existing Deal so two actors cannot both succeed. For `start_deal` there is no Deal yet: `Listings.mark_in_hold` must be an atomic “only if Active and visible” change that raises otherwise, and wallets are locked in ascending User-id order.
* **E-3 Money:** Whole PKR integers only (no floats). Balances never negative. Every movement has a ledger entry, including test funds (reason “test funds”). Never call a payment service.
* **E-4 Decline:** Only the Seller, only while in Hold, only with no open Dispute and not referred to Admin, reason required; it is a Refund with reason “declined by Seller”.
* **E-5 Deal states:** Only `Hold`, `Released`, `Refunded`. Do not add “Pending”, “Declined” etc. Disputes and Admin referral are flags, not states.
* **E-6 Banned Seller (BR-19):** Moderation hides the Seller’s Listings through `Listings.set_seller_hidden` and refers their Deals through `Escrow.refer_seller_deals_to_admin`. A referred Deal has no Auto-release, no Buyer warning and no Decline until an Admin decides (assumptions AA-1, AA-2).
* **E-7 Listing transitions:** Listing status changes only along the table in `architecture.md` §6. Any other transition is an error (for example `return_to_active` is valid only from In Hold; Admin removal is refused while In Hold, AA-3).
* **A-1 Authorization:** Enforce role, ownership and Seller/Buyer checks in the module service functions, not only in templates or views. Every data-changing service function takes the acting `Actor` (Shared kernel). The Scheduler and internal calls use the `SYSTEM` actor, which only time-driven operations accept (ADR-005). The Shared kernel access-policy helper holds generic checks only; module-specific rules live in the owning module.
* **N-1 Email:** Call `Notifications.enqueue(...)` inside the caller’s transaction. Never send email directly or inside a loop of business logic.
* **X-1 Boundary test:** Keep one automated test, using only Python’s standard library (`ast`), that fails if any import breaks D-1, D-2 or D-7. Update the allowed list only together with `architecture.md` §6 and human approval.

## 6. Technology and project structure

* **Agreed (ADR-001/002):** Python with Django (server-rendered templates), PostgreSQL. Photos on the file system behind a storage interface.
* One top-level package per module, with a clearly marked public interface (`api`) and private internals.
* Tests live next to the module they test. Boundary and critical cases from PRD §10 (also summarised in PRD §13) must have automated tests that use an injected clock: `AC-05c`, `AC-05d`, `AC-09e`, `AC-09f`, `AC-10c`, `AC-10d`, `AC-10e`, `AC-11c`, `AC-11d`, `AC-11e`, `AC-15a`, `AC-16a-c`, `AC-NFR04a`.
* Keep names in English and consistent with the PRD glossary. Keep functions small; do not add abstraction layers “for the future”.
* Do not prescribe what the PRD does not ask for: no extra user roles, search filters, ratings, notifications other than email.

> **For the first task (proposing a project structure) deliver:** a folder/module tree, each module’s public interface (names only), the allowed-dependency list, and where each ASR is handled. Do not implement the product. Do not write business code or function bodies.

## 7. Do not do without human approval

Stop and ask (describe the problem, the options and the effect) before you:
* add or replace a framework, database, queue, cache, search engine or any external service or paid dependency;
* add, merge, split or rename a module, or change a dependency direction;
* add a port or change who implements one;
* change a Deal or Listing state, or add a state;
* change an ADR or PRD rule, or work around one;
* change who may perform an action;
* add a feature, field or screen that is not traceable to a PRD requirement;
* change the database ownership of a table.

## 8. Ambiguity and conflicts

* If the PRD is silent or has an open question (`OQ-xx` in PRD §12), do not guess. Choose the smallest behaviour that does not break a rule, write the assumption in a comment `ASSUMPTION(OQ-xx): …`, and list it in your reply. Do not hard-code values for open questions (domains, durations, limits) inside logic. Put each in a clearly named setting with a working default, mark the default `ASSUMPTION(OQ-xx)` and list it in your reply for human confirmation. Never switch a required PRD feature off or make it unusable to avoid choosing a value (for example, an empty domain list that blocks every registration, or a disabled Reminder).
* The assumptions AA-1 to AA-4 in `architecture.md` §12 are already decided; follow them and do not re-decide them.
* If two documents conflict, follow the order in section 2 and report the conflict.
* If a requirement seems to force a rule in this file to be broken, stop and report it instead of breaking it.
* Respect all Accepted ADRs. To disagree with one, write a short proposal (context, alternative, trade-off) for the team; do not just implement your alternative.

## 9. How to report

At the end of every task say:
1. what you changed,
2. which modules and interfaces it touched,
3. which PRD items it covers (FR/BR/AC ids),
4. any assumptions made, and
5. anything you did not do because section 7 required approval.


## Update 2026-11-29 (S11, ADR-009)

* Messaging, moderation, Disputes, Auto-release, Reminder and Relist are now in scope. Follow the same rules: business time only from the injected Clock, money moves only inside `escrow` with `transaction.atomic` and `select_for_update`, other modules only through `api.py` facades, and every new email goes through the notification outbox.
* A Dispute decision must check `now < auto_release_at` inside the locked transaction (BR-24).
