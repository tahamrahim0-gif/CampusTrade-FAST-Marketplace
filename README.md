# CampusTrade · FAST-NUCES Student Marketplace

CampusTrade lets verified FAST students list used items, message sellers and arrange campus handovers. A simulated wallet holds the price until the buyer confirms receipt or a dispute is resolved. All balances are in demo PKR. The app never moves real money.

**Python 3.12 · Django 5.1 · PostgreSQL 16 · SE-1001 team project**

![CampusTrade buyer dashboard with wallet balance and marketplace shortcuts](docs/screenshots/buyer-home.png)

## Follow a trade

1. **Find an item.** Search active listings by keyword or category. Sellers can post up to five photos and renew listings after 14 days.
2. **Arrange the handover.** Message the seller from the listing. Buying puts the price on hold. A seller who declines gives a reason and the buyer gets a refund.
3. **Settle the deal.** Confirm receipt to release the funds or open a dispute for an administrator. With scheduled jobs running, eligible deals release automatically after seven days following a day-six warning.

| Search the marketplace | Message a seller |
| --- | --- |
| ![Browse listings and filter by category](docs/screenshots/browse.png) | ![Conversation about a listing](docs/screenshots/seller-thread.png) |
| **Review a disputed deal** | **Moderate reports and accounts** |
| ![Deal and dispute details](docs/screenshots/deal-dispute.png) | ![Administrator panel](docs/screenshots/admin-panel.png) |

[Mobile browsing screenshot](docs/screenshots/phone-browse.png) · [Architecture diagram](docs/architecture-diagram.png) · [Design decisions](docs/adr/)

## Run locally on Windows

Install Python 3.12 and Docker Desktop. Start Docker Desktop, then run these commands in PowerShell from the repository root. Docker runs only PostgreSQL.

```powershell
cd product
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For a fresh setup, replace the placeholder DJANGO_SECRET_KEY in `.env` with a random value. Keep the file local. The default database values match the included Compose file. If PostgreSQL is already installed, you can create a database with matching credentials and skip the Docker command.

```powershell
docker compose up -d --wait db
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py seed_history
.\.venv\Scripts\python.exe manage.py runserver
```

Open [localhost](http://127.0.0.1:8000/). The two seed commands are optional and intended for a fresh local demo. Sign in as `ali.demo@nu.edu.pk` with `demo-pass-123` or as `demo.seller@nu.edu.pk` with `demo-seller-123`. These accounts are fictional. Use them only in development.

To try registration, use a qualifying FAST email address and look for the verification link in the server console. Run `.\.venv\Scripts\python.exe manage.py run_scheduler` in a second terminal inside `product` for scheduled jobs and queued notifications.

## Verify and explore

From `product`, with PostgreSQL running, use the following commands. The database user needs permission to create a test database.

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

The app uses one Django deployment with separate modules for accounts, listings, messaging, escrow, moderation and notifications. [Escrow](product/escrow/) owns wallet changes. The [scheduler](product/scheduler/) runs time-based transitions. See the [architecture notes](docs/architecture.md), [requirements](docs/PRD.md), [tests](product/tests/) and [demo photo credits](product/listings/demo_photos/CREDITS.md).

## Team

Taham Rahim led planning and the account and verification foundations. Muhammad Abdullah Samra and Muhammad Atique worked together on the marketplace features and final review. Under the course workflow, Claude generated the original code and documentation. The team defined requirements, reviewed outputs and made acceptance decisions.
