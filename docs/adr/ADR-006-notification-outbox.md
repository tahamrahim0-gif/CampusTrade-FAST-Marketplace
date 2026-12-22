# ADR-006: Notifications – transactional outbox and a separate email sender

* **Status:** Accepted
* **Date:** 9 November 2026
* **Revised:** 15 November 2026 (port wiring referenced to ADR-007)
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

Email is the only notification channel (BR-13). Many events send email: Reminder, new message, Deal changes (including Decline and the new Buyer warning), Dispute and Report outcomes (FR-14). FR-14’s edge case says: if an email fails to send, the event still takes effect and the failure is recorded. At the same time, NFR-04 (reliability) says a Deal change must be all-or-nothing, so an email must not be sent for a change that was rolled back.

**Drivers:** FR-14, BR-13, NFR-04 (reliability), BR-25, C-02/C-03 (email service is the only external service).

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Send email directly inside the business function** | Simple | If the mail server is slow or down, the Deal action fails or hangs; if the transaction rolls back after the email left, the user was told something false. |
| **B. Fire-and-forget background thread** | Non-blocking | Lost on restart; no record of failures. |
| **C. Outbox: write a “to be sent” row in the same transaction, a sender sends it later** | Email exists only if the change was committed; failure never blocks the business action; failures and retries are recorded | A small delay (seconds) before emails go out. |

## Decision

Modules never talk to the mail server. They call `Notifications`’ `enqueue(recipient_user_id, kind, data)` inside their own transaction.

`Notifications` stores the message in an outbox table. The `Scheduler` periodically asks `Notifications` to send pending messages. Each message gets a status (pending, sent, failed) and an attempt count; a failed message is retried a few times and then left as failed for the team to see. The sender takes pending rows in a way that two runs cannot send the same row twice (jobs are idempotent, rule T-4).

`Notifications` finds the address through a small port `EmailAddressProvider` that it owns and `Accounts` implements. The port is connected only in `config` (ADR-007). This avoids a circular dependency `Accounts` ↔ `Notifications`.

Email text is kept as simple templates inside `Notifications`. Verification and password-reset links use the same outbox.

## Rationale

C is the only option that keeps both promises: the email matches what was committed, and an unreachable mail server cannot undo a Deal change.

## Consequences

* **Good:** FR-14’s edge case becomes a normal path, and the outbox table is easy to show in the demo.
* **Bad:** Emails are not instant. For a marketplace with a 7-day Auto-release this is fine.
* **Bad:** One more table and one more job.
