# Hypofriend ads digest → Telegram (manual Cookie auth)

## Goal

Build a lightweight Python service that calls the hidden GraphQL API (`POST https://hypofriend.de/property-search-api`) for your **saved search ID**, stores results in **SQLite** for dedupe/history, and sends a **6-hour digest** into a **Telegram group**.Because login is **magic-link only**, we’ll start with the cheapest reliable auth: **manual cookie refresh**.

## Key decision (auth)

- **Manual Cookie auth (chosen)**: you log in in a browser, copy the `Cookie:` header (or specific session cookies), paste into `.env`. The bot uses it until it expires; when it breaks (401/redirect), you refresh the cookie.
- We’ll design the code so you can later swap auth for **email inbox automation** or **headless persistent profile** if cookie expiry becomes too frequent.

## Architecture

```mermaid
flowchart TD
  scheduler[CronOrSystemdTimer] --> run[BotRun]
  run --> api[GraphQLQueryExposesWithCookie]
  api --> store[SQLiteStore]
  store --> diff[ComputeNewAndPriceChanges]
  diff --> tg[SendTelegramDigestToGroup]
```



## Data flow

- **Input**: saved search id (already in your GraphQL query): `77a4dae2-1e62-52ff-811e-e8389f57cb40`.
- **Fetch**: paginate `exposes(id, offset, limit)` until done.
- **Store**: SQLite table keyed by `exposes.id`, tracking `first_seen_at`, `last_seen_at`, `last_price`, and a few descriptive fields.
- **Digest** (every 6h):
- Section A: **New since last run** (IDs never seen before).
- Section B: **Price changes since last run** (stored `last_price` differs).
- **Send**: one Telegram message to the group chat_id.

## Repo layout to create

- [`bot/`](bot/)
- [`bot/config.py`](bot/config.py) env parsing (`HYPO_COOKIE`, `SEARCH_ID`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`)
- [`bot/hypofriend/client.py`](bot/hypofriend/client.py) httpx client calling `property-search-api`
- [`bot/storage.py`](bot/storage.py) SQLite schema + upserts
- [`bot/digest.py`](bot/digest.py) compute “new” + “price changes”
- [`bot/telegram.py`](bot/telegram.py) Telegram Bot API sender
- [`bot/main.py`](bot/main.py) CLI entrypoint
- [`docker/Dockerfile`](docker/Dockerfile) and [`docker/docker-compose.yml`](docker/docker-compose.yml)
- [`.env.example`](.env.example)
- [`README.md`](README.md) including:
- How to copy the `Cookie` header safely
- How to get the Telegram **group** chat_id
- How to schedule every 6h (cron/systemd)

## Local → Docker → Hetzner

- **Local**: run `python -m bot.main` with `.env`.
- **Docker**: run the one-shot container; schedule externally.
- **Hetzner**: smallest VPS + docker + cron/systemd timer; mount a volume for SQLite.