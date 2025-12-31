FROM python:3.11-slim

WORKDIR /app

# Install sqlite3 for database inspection
RUN apt-get update && apt-get install -y sqlite3 && rm -rf /var/lib/apt/lists/*

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY bot/ ./bot/

# Create data directory for SQLite
RUN mkdir -p /app/data

# Default command: update database with all properties and details
CMD ["python", "-m", "bot.main", "update"]

