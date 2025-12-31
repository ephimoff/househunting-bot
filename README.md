# Hypofriend Property Search Bot

A lightweight Python service that monitors Hypofriend property listings and provides detailed property information via Telegram.

## Features

- Fetches all property listings from Hypofriend's GraphQL API
- Downloads detailed information for each property (photos, descriptions, geo coordinates, etc.)
- Stores everything in SQLite database
- Interactive Telegram bot that responds to user commands on-demand
- No scheduled digests - all data comes from local database

## Quick Start

### 1. Prerequisites

- Docker & Docker Compose
- A Telegram bot token (create via [@BotFather](https://t.me/BotFather))
- A Hypofriend account with a saved search

### 2. Get Your Hypofriend Cookie & Search ID

1. Log in to [hypofriend.de](https://hypofriend.de) in your browser
2. Open Developer Tools (F12) → **Network** tab
3. Navigate to your saved property search
4. Look for a request to `property-search-api`
5. Click on it → **Headers** → **Request Headers** → copy the entire **Cookie** value
6. Click on **Payload** tab → find the `variables` → copy the `id` value (this is your **Search ID**)

### 3. Get Your Telegram Bot Token & Chat ID

**Create a bot:**

1. Message [@BotFather](https://t.me/BotFather) on Telegram
2. Send `/newbot` and follow prompts
3. Copy the bot token

**Get group chat ID:**

1. Add your bot to the Telegram group
2. Send a message in the group
3. Open: `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates`
4. Find `"chat":{"id":-100...}` — that negative number is your chat ID

### 4. Configure

```bash
cp .env.example .env
```

Edit `.env`:

```
HYPO_COOKIE=your_cookie_here
SEARCH_ID=your_search_id_here
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_CHAT_ID=-1001234567890
```

### 5. Run

**Option A: Interactive Bot (Recommended)**

Run the bot as a persistent daemon that responds to Telegram commands:

```bash
docker compose up -d bot-daemon
```

The bot will run continuously and respond to commands in Telegram:

- `/help` - Show all available commands
- `/digest` - Get digest of new listings and price changes
- `/digest update` - Update database first, then get digest
- `/latest [N]` - Show latest N properties (default: 10)
- `/cheapest [N]` - Show top N cheapest properties
- `/cheapest_per_sqm [N]` - Show top N cheapest per m²
- `/largest [N]` - Show top N largest properties
- `/update` - Update database with latest listings
- `/status` - Show database status

**Stop the daemon:**

```bash
docker compose stop bot-daemon
```

**View logs:**

```bash
docker compose logs -f bot-daemon
```

**Option B: Update Database**

Update the database with all properties and their detailed information:

```bash
# Fetch all properties and download detailed data for new ones
docker compose run --rm bot update
```

This will:

1. Fetch all properties from your search
2. Store basic info for new properties
3. Download detailed information (photos, descriptions, etc.) for properties that don't have it yet

**Note:** The first run will take longer as it fetches details for all properties. Subsequent runs only fetch details for new properties.

**Option C: Check Database Statistics**

View what's in your database:

```bash
# Show database statistics
docker compose run --rm bot stats
```

This shows:

- Total number of properties
- How many have detailed data vs. basic data only
- Breakdown by property type and city
- Price statistics

**Option D: Direct Database Access**

For advanced queries, you can access the SQLite database directly:

```bash
# Open SQLite shell
docker compose run --rm bot sqlite3 /app/data/hypofriend.db

# Or run queries directly
docker compose run --rm bot sqlite3 /app/data/hypofriend.db "SELECT COUNT(*) FROM exposes;"
docker compose run --rm bot sqlite3 /app/data/hypofriend.db "SELECT id, title, price, city FROM exposes LIMIT 10;"
```

## Running as a Service

**For interactive bot (daemon mode):**

The bot runs continuously and responds to commands. Just start it:

```bash
docker compose up -d bot-daemon
```

It will automatically restart if it crashes (unless stopped manually).

**For scheduled database updates:**

Set up a cron job to update the database daily (or as often as you want):

```bash
crontab -e
```

Add:

```
# Update database daily at 2 AM (fetches all properties and their details)
0 2 * * * cd /path/to/househunting && docker compose run --rm bot update >> /var/log/hypofriend-bot.log 2>&1
```

The bot will:

- Fetch all properties from your search
- Store new properties
- Download detailed information for properties that don't have it yet

Users can also trigger updates manually via `/update` command in Telegram.

## Cookie Refresh

When the cookie expires (you'll see auth errors), just:

1. Log in to hypofriend.de
2. Copy the new cookie
3. Update `.env`

## Troubleshooting

**"Missing required environment variable"**

- Make sure `.env` exists and has all required values

**"Authentication failed - cookie may have expired"**

- Refresh your cookie (see above)

**"Telegram API error"**

- Verify bot token is correct
- Make sure bot is added to the group
- Check chat ID is correct (must be negative for groups)

**No output / empty digest**

- First run will show all current listings as "new"
- Subsequent runs only show changes since last run
