"""Telegram Bot API integration."""
import httpx
import logging
from typing import Optional

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org/bot"


class TelegramBot:
    """Telegram Bot API client."""
    
    def __init__(self, bot_token: str, chat_id: str):
        """
        Initialize Telegram bot.
        
        Args:
            bot_token: Telegram bot token
            chat_id: Chat ID (group or channel) to send messages to
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_url = f"{TELEGRAM_API_BASE}{bot_token}"
        self.client = httpx.Client(timeout=30.0)
    
    def send_message(self, text: str, parse_mode: Optional[str] = "Markdown") -> bool:
        """
        Send a message to the configured chat.
        
        Args:
            text: Message text
            parse_mode: Parse mode (Markdown or HTML), None for plain text
            
        Returns:
            True if successful, False otherwise
        """
        url = f"{self.api_url}/sendMessage"
        
        # Try with parse_mode first, then fallback to plain text if it fails
        for attempt_parse_mode in [parse_mode, None]:
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "disable_web_page_preview": False
            }
            
            if attempt_parse_mode:
                payload["parse_mode"] = attempt_parse_mode
            
            try:
                response = self.client.post(url, json=payload)
                
                # Always try to parse the response to get error details
                try:
                    result = response.json()
                except Exception:
                    result = {}
                
                if response.status_code == 200 and result.get("ok"):
                    if attempt_parse_mode != parse_mode:
                        logger.info(f"Message sent successfully (without parse_mode) to chat {self.chat_id}")
                    else:
                        logger.info(f"Message sent successfully to chat {self.chat_id}")
                    return True
                else:
                    # If this was the first attempt with parse_mode, try without it
                    if attempt_parse_mode and attempt_parse_mode == parse_mode:
                        logger.warning(f"Failed with parse_mode={parse_mode}, retrying without parse_mode...")
                        continue
                    
                    # Log the full error response
                    error_desc = result.get("description", "Unknown error")
                    error_code = result.get("error_code", response.status_code)
                    logger.error(f"Telegram API error ({error_code}): {error_desc}")
                    
                    # Provide helpful guidance for common errors
                    if "chat not found" in error_desc.lower():
                        logger.error("")
                        logger.error("=" * 60)
                        logger.error("CHAT NOT FOUND - Troubleshooting steps:")
                        logger.error("1. Make sure your bot is added to the group/channel")
                        logger.error("2. Send a message in the group to activate it")
                        logger.error("3. Verify your chat ID is correct:")
                        logger.error(f"   Current chat ID: {self.chat_id}")
                        logger.error("   - For groups: should be negative (e.g., -1001234567890)")
                        logger.error("   - Get it from: https://api.telegram.org/bot<TOKEN>/getUpdates")
                        logger.error("4. Make sure the bot has permission to send messages")
                        logger.error("=" * 60)
                        logger.error("")
                    
                    logger.error(f"Full response: {result}")
                    logger.error(f"Message length: {len(text)} characters")
                    logger.error(f"Message preview: {text[:500]}")
                    return False
                    
            except httpx.HTTPStatusError as e:
                # If this was the first attempt with parse_mode, try without it
                if attempt_parse_mode and attempt_parse_mode == parse_mode:
                    logger.warning(f"HTTP error with parse_mode={parse_mode}, retrying without parse_mode...")
                    continue
                
                # Try to get error details from response
                try:
                    error_data = e.response.json()
                    logger.error(f"HTTP error sending message: {e.response.status_code} - {error_data.get('description', str(e))}")
                except Exception:
                    logger.error(f"HTTP error sending message: {e}")
                return False
            except Exception as e:
                logger.error(f"Error sending message: {e}")
                return False
        
        return False
    
    def send_photo(self, photo_url: str, caption: str, parse_mode: Optional[str] = "Markdown") -> bool:
        """
        Send a photo with caption to the configured chat.
        
        Args:
            photo_url: URL of the photo
            caption: Caption text
            parse_mode: Parse mode (Markdown or HTML), None for plain text
            
        Returns:
            True if successful, False otherwise
        """
        url = f"{self.api_url}/sendPhoto"
        
        for attempt_parse_mode in [parse_mode, None]:
            payload = {
                "chat_id": self.chat_id,
                "photo": photo_url,
                "caption": caption,
                "disable_web_page_preview": False
            }
            
            if attempt_parse_mode:
                payload["parse_mode"] = attempt_parse_mode
            
            try:
                response = self.client.post(url, json=payload)
                result = response.json()
                
                if response.status_code == 200 and result.get("ok"):
                    return True
                elif attempt_parse_mode == parse_mode:
                    continue
                else:
                    logger.error(f"Failed to send photo: {result.get('description', 'Unknown error')}")
                    return False
            except Exception as e:
                if attempt_parse_mode == parse_mode:
                    continue
                logger.error(f"Error sending photo: {e}")
                return False
        
        return False
    
    def close(self):
        """Close the HTTP client."""
        self.client.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

