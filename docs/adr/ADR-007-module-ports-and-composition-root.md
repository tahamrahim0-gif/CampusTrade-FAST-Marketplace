# ADR-007: Module callbacks through ports, wired only in a `config` composition root

* **Status:** Accepted
* **Date:** 15 November 2026
* **Deciders:** Taham Rahim, Abdullah Samra, M. Attique

## Context

Two places need a module to call “back” into a module that is not allowed to be imported: `Notifications` must find a User’s email address (owned by `Accounts`), and `Accounts` must trigger wallet creation at verification (owned by `Escrow`). Importing the other module directly would create cycles (`Accounts` ↔ `Notifications`) or a forbidden dependency (`Accounts` → `Escrow`). In the first AI validation run the agent also added a `config/` package that depended on every module and that modules started to import; this showed that the rules for wiring were missing from our context.

**Drivers:** ADR-001 (clear boundaries), ADR-003 (wallet on verification), ADR-006 (email address lookup), the no-cycles rule.

## Alternatives considered

| Option | For | Against |
| :--- | :--- | :--- |
| **A. Import the other module directly** | Simplest | Creates cycles or forbidden dependencies; boundaries erode. |
| **B. Events / signals between modules** | Loose coupling | Hidden control flow; a crash between handler and sender breaks atomicity (NFR-04); hard for an agent to follow. |
| **C. A port (small interface) owned by the module that needs the callback, implemented by the other module, connected in one `config` composition root** | Explicit, testable (a test can pass a fake), one transaction, no cycles | One more file to wire for each port; the `config` package must be kept thin. |

## Decision

Option C. The module that **needs** a callback owns a port in `<module>/ports` and exports it through `<module>/api`. The module that **provides** the behaviour implements it. Only the `config` package connects the two at startup, together with the `Clock` and settings. `config` contains no business logic and **no module may import `config`** (modules may read Django’s `settings`).

Current ports:

| Port | Owned by | Implemented by | Purpose |
| :--- | :--- | :--- | :--- |
| `EmailAddressProvider` | `Notifications` | `Accounts` | Find a User’s email address. |
| `UserVerifiedListener` | `Accounts` | `Escrow` | Create the wallet inside the verification transaction. |

A new port is an architectural change and needs human approval (`AGENTS.md` section 7).

## Rationale

C is the only option that keeps the dependency list in `architecture.md` §6 acyclic without hidden control flow, and it keeps both callbacks inside the caller’s transaction.

## Consequences

* **Good:** The dependency list stays acyclic and checkable by the import test (rule X-1).
* **Good:** Modules can be tested with fake ports.
* **Bad:** If `config` wiring is forgotten, the callback silently does nothing; startup must fail if a required port is not connected.
* **Bad:** Each new port adds wiring work.
