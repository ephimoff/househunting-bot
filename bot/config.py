"""Configuration management from environment variables."""
import os
from typing import Optional
from dotenv import load_dotenv

# Load .env file if it exists
load_dotenv()


class Config:
    """Application configuration loaded from environment variables."""
    
    def __init__(self):
        self.hypo_cookie: str = self._get_required("HYPO_COOKIE")
        self.search_id: str = self._get_required("SEARCH_ID")
        self.telegram_bot_token: str = self._get_required("TELEGRAM_BOT_TOKEN")
        self.telegram_chat_id: str = self._get_required("TELEGRAM_CHAT_ID")
        self.db_path: str = os.getenv("DB_PATH", "data/hypofriend.db")
        
    def _get_required(self, key: str) -> str:
        """Get a required environment variable."""
        value = os.getenv(key)
        if not value:
            raise ValueError(f"Missing required environment variable: {key}")
        return value
    
    @staticmethod
    def load() -> "Config":
        """Load configuration from environment."""
        return Config()

