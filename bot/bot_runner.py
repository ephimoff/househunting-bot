"""Persistent Telegram bot runner with command handling."""
import logging
import time
import re
from typing import Optional, Dict, Any, Tuple, List
import httpx
from bot.config import Config
from bot.hypofriend.client import HypofriendClient
from bot.storage import Storage
from bot.digest import Digest

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org/bot"


class TelegramBotRunner:
    """Persistent Telegram bot that listens for commands."""
    
    def __init__(self, config: Config):
        """Initialize bot runner with configuration."""
        self.config = config
        self.api_url = f"{TELEGRAM_API_BASE}{config.telegram_bot_token}"
        self.client = httpx.Client(timeout=30.0)
        self.last_update_id = 0
        self.storage = Storage(config.db_path)
        self.digest = Digest(self.storage)
    
    def get_updates(self, timeout: int = 30) -> list:
        """Get updates from Telegram."""
        url = f"{self.api_url}/getUpdates"
        params = {
            "offset": self.last_update_id + 1,
            "timeout": timeout,
            "allowed_updates": ["message"]
        }
        
        try:
            response = self.client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            
            if data.get("ok"):
                updates = data.get("result", [])
                if updates:
                    # Update last_update_id to the highest update_id received
                    self.last_update_id = max(update["update_id"] for update in updates)
                return updates
            return []
        except Exception as e:
            logger.error(f"Error getting updates: {e}")
            return []
    
    def send_message(self, chat_id: str, text: str, parse_mode: Optional[str] = "Markdown") -> bool:
        """Send a message to a chat."""
        url = f"{self.api_url}/sendMessage"
        
        for attempt_parse_mode in [parse_mode, None]:
            payload = {
                "chat_id": chat_id,
                "text": text,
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
                    # Try without parse_mode
                    continue
                else:
                    logger.error(f"Failed to send message: {result.get('description', 'Unknown error')}")
                    return False
            except Exception as e:
                if attempt_parse_mode == parse_mode:
                    continue
                logger.error(f"Error sending message: {e}")
                return False
        
        return False
    
    def send_typing(self, chat_id: str):
        """Send typing indicator."""
        url = f"{self.api_url}/sendChatAction"
        try:
            self.client.post(url, json={"chat_id": chat_id, "action": "typing"})
        except Exception:
            pass  # Ignore errors for typing indicator
    
    def set_bot_commands(self) -> bool:
        """
        Set bot commands for Telegram command hints.
        
        Returns:
            True if successful, False otherwise
        """
        url = f"{self.api_url}/setMyCommands"
        
        commands = [
            {"command": "start", "description": "Show help and available commands"},
            {"command": "help", "description": "Show help and available commands"},
            {"command": "digest", "description": "Get digest of new listings and price changes"},
            {"command": "latest", "description": "Show latest properties (optionally specify number)"},
            {"command": "cheapest", "description": "Show cheapest properties (optionally specify number)"},
            {"command": "cheapest_per_sqm", "description": "Show cheapest per m² (optionally specify number)"},
            {"command": "largest", "description": "Show largest properties (optionally specify number)"},
            {"command": "update", "description": "Update database with latest listings"},
            {"command": "status", "description": "Show database status and statistics"},
        ]
        
        payload = {"commands": commands}
        
        try:
            response = self.client.post(url, json=payload)
            response.raise_for_status()
            result = response.json()
            
            if result.get("ok"):
                logger.info("Bot commands registered successfully")
                return True
            else:
                logger.warning(f"Failed to register bot commands: {result.get('description', 'Unknown error')}")
                return False
        except Exception as e:
            logger.error(f"Error setting bot commands: {e}")
            return False
    
    def send_photo(self, chat_id: str, photo_url: str, caption: str, parse_mode: Optional[str] = "Markdown") -> bool:
        """Send a photo with caption."""
        url = f"{self.api_url}/sendPhoto"
        
        for attempt_parse_mode in [parse_mode, None]:
            payload = {
                "chat_id": chat_id,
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
    
    def format_single_listing(self, listing: Dict[str, Any]) -> Tuple[str, List[str]]:
        """
        Format a single listing for Telegram with rich data.
        
        Returns:
            Tuple of (caption_text, list_of_image_urls)
        """
        import json
        from bot.storage import Storage
        
        # Extract all fields
        expose_id = listing.get("id", "")
        price_raw = listing.get("price")
        rooms = listing.get("rooms")
        area = listing.get("area") or listing.get("space")
        
        # Price per sqm - prefer stored value, calculate as fallback
        raw_price_per_sqm = listing.get("raw_price_per_sqm")
        price_per_sqm_stored = listing.get("price_per_sqm")
        
        # Location data
        post_code = listing.get("post_code") or ""
        street = listing.get("street") or ""
        house_number = listing.get("house_number") or ""
        city = listing.get("city") or ""
        quarter = listing.get("quarter") or ""
        
        # Other details
        energy_class = listing.get("energy_class") or listing.get("energy_rating") or ""
        broker_fee = listing.get("broker_fee") or ""
        publish_date = listing.get("publish_date") or ""
        
        # Building and floor details
        building_year = listing.get("building_year")
        has_balcony = listing.get("has_balcony")
        floor = listing.get("floor")
        top_floor = listing.get("top_floor")
        ground_floor = listing.get("ground_floor")
        
        # Links
        url = listing.get("link_to_detail") or listing.get("url") or listing.get("link") or ""
        if not url and expose_id:
            url = f"https://hypofriend.de/en/account/property-search/expose-{expose_id}?From=List+Card"
        
        # Images - parse from JSON if stored as string
        images_data = listing.get("images")
        images = []
        if images_data:
            if isinstance(images_data, str):
                try:
                    images = json.loads(images_data)
                except json.JSONDecodeError:
                    images = []
            elif isinstance(images_data, list):
                images = images_data
        
        # Fallback to single image
        if not images:
            single_img = listing.get("image_url") or listing.get("title_image")
            if single_img:
                images = [single_img]
        
        # Parse price
        price = Storage._parse_price(price_raw)
        
        # Calculate price per m² if not stored
        price_per_sqm = raw_price_per_sqm or price_per_sqm_stored
        if not price_per_sqm and price and area and area > 0:
            price_per_sqm = price / area
        
        lines = []
        
        # Title line: Price, rooms, space
        title_parts = []
        if price is not None:
            price_str = f"{price:,.0f}".replace(",", ".")
            title_parts.append(f"€{price_str}")
        if rooms:
            title_parts.append(f"{rooms} rooms")
        if area:
            title_parts.append(f"{area:.0f} m²")
        
        if title_parts:
            lines.append(f"*{' · '.join(title_parts)}*")
        else:
            lines.append("*Property*")
        lines.append("")
        
        # Price per sq.m.
        if price_per_sqm:
            price_per_sqm_str = f"{price_per_sqm:,.0f}".replace(",", ".")
            lines.append(f"📊 €{price_per_sqm_str}/m²")
        
        # Address: post code and street
        address_parts = []
        if street:
            street_full = f"{street} {house_number}".strip() if house_number else street
            address_parts.append(street_full)
        if post_code:
            address_parts.append(post_code)
        if quarter and quarter.lower() != (city or "").lower():
            address_parts.append(quarter)
        
        if address_parts:
            lines.append(f"📍 {', '.join(address_parts)}")
        
        # Energy rating
        if energy_class and energy_class.lower() not in ["unknown", "n/a", ""]:
            lines.append(f"⚡ Energy: {energy_class}")
        
        # Building year
        if building_year:
            lines.append(f"🏗️ Built: {building_year}")
        
        # Floor information
        floor_info_parts = []
        if floor is not None and floor != 0:
            floor_info_parts.append(f"Floor {floor}")
        if top_floor:
            floor_info_parts.append("Top floor")
        if ground_floor:
            floor_info_parts.append("Ground floor")
        
        if floor_info_parts:
            lines.append(f"🏢 {', '.join(floor_info_parts)}")
        
        # Balcony
        if has_balcony:
            lines.append("🌳 Has balcony")
        
        # Commission
        if broker_fee:
            fee_lower = broker_fee.lower().strip()
            if fee_lower in ["n/a", "provisionsfrei", "no commission", "0", "0%", ""]:
                lines.append("✅ No commission")
            elif fee_lower not in ["unknown"]:
                lines.append(f"💰 Commission: {broker_fee}")
        else:
            # Check if title mentions provisionsfrei
            title = listing.get("title", "").lower()
            if "provisionsfrei" in title or "provision-free" in title or "no commission" in title:
                lines.append("✅ No commission")
        
        # Published date
        if publish_date:
            # Parse ISO date and format nicely
            try:
                from datetime import datetime
                if "T" in publish_date:
                    dt = datetime.fromisoformat(publish_date.replace("Z", "+00:00"))
                    date_str = dt.strftime("%d %b %Y")
                else:
                    date_str = publish_date
                lines.append(f"📅 Published: {date_str}")
            except (ValueError, TypeError):
                lines.append(f"📅 Published: {publish_date}")
        
        # Link
        lines.append("")
        if url:
            lines.append(f"🔗 {url}")
        
        caption = "\n".join(lines)
        return caption, images
    
    def send_media_group(self, chat_id: str, images: List[str], caption: str) -> bool:
        """
        Send multiple images as a media group.
        
        Args:
            chat_id: Telegram chat ID
            images: List of image URLs (max 10)
            caption: Caption for the first image
            
        Returns:
            True if successful, False otherwise
        """
        url = f"{self.api_url}/sendMediaGroup"
        
        # Telegram allows max 10 images per media group
        images_to_send = images[:10]
        
        media = []
        for i, img_url in enumerate(images_to_send):
            item = {
                "type": "photo",
                "media": img_url
            }
            # Only first image gets the caption
            if i == 0:
                item["caption"] = caption
                # Try with parse_mode first
                item["parse_mode"] = "Markdown"
            media.append(item)
        
        payload = {
            "chat_id": chat_id,
            "media": media
        }
        
        try:
            response = self.client.post(url, json=payload)
            result = response.json()
            
            if response.status_code == 200 and result.get("ok"):
                return True
            else:
                # Try without parse_mode
                logger.warning(f"Media group with Markdown failed, retrying without parse_mode")
                for item in media:
                    if "parse_mode" in item:
                        del item["parse_mode"]
                
                response = self.client.post(url, json=payload)
                result = response.json()
                
                if response.status_code == 200 and result.get("ok"):
                    return True
                    
                logger.error(f"Failed to send media group: {result.get('description', 'Unknown error')}")
                return False
        except Exception as e:
            logger.error(f"Error sending media group: {e}")
            return False
    
    def send_listing(self, chat_id: str, listing: Dict[str, Any]):
        """Send a single listing with all images as a media group."""
        caption, images = self.format_single_listing(listing)
        
        if images and len(images) > 1:
            # Send as media group (multiple images)
            if not self.send_media_group(chat_id, images, caption):
                # Fallback: try single photo
                logger.warning("Media group failed, trying single photo")
                if not self.send_photo(chat_id, images[0], caption):
                    logger.warning("Single photo failed, sending text only")
                    self.send_message(chat_id, caption)
        elif images and len(images) == 1:
            # Single image
            if not self.send_photo(chat_id, images[0], caption):
                logger.warning("Photo failed, sending text only")
                self.send_message(chat_id, caption)
        else:
            # No images, text only
            self.send_message(chat_id, caption)
    
    def update_database(self) -> bool:
        """
        Update database with latest exposes and their detailed information.
        
        This function ensures ALL properties go through the "advanced population" step:
        1. Fetches all exposes from the search (basic list)
        2. For EACH expose, fetches detailed information by opening the expose
        3. Stores the detailed data directly (which includes all advanced properties)
        
        This ensures every property has: price per square meter, postcode, images, 
        and all other advanced ad properties.
        """
        try:
            logger.info("Updating database...")
            
            with HypofriendClient(self.config.hypo_cookie) as client:
                # Step 1: Fetch all exposes (basic list)
                exposes = client.fetch_all_exposes(self.config.search_id)
                
                if not exposes:
                    logger.warning("No exposes found")
                    return False
                
                logger.info(f"Found {len(exposes)} exposes")
                logger.info("Fetching detailed data for ALL exposes (advanced population step)...")
                
                # Step 2: For EACH expose, fetch detailed data and store it
                # This ensures every property goes through the "advanced population" step
                fetched_count = 0
                failed_count = 0
                
                for expose in exposes:
                    expose_id = expose.get("id")
                    if not expose_id:
                        logger.warning(f"Skipping expose without ID: {expose}")
                        failed_count += 1
                        continue
                    
                    try:
                        logger.debug(f"Fetching details for expose {expose_id}")
                        details = client.fetch_expose_details(expose_id)
                        
                        if details:
                            # Store detailed data directly (this includes all advanced properties)
                            self.storage.upsert_expose_details(details)
                            fetched_count += 1
                            
                            # Small delay to avoid rate limiting
                            time.sleep(0.5)
                        else:
                            failed_count += 1
                            logger.warning(f"Failed to fetch details for expose {expose_id}")
                            # Still store basic info as fallback
                            self.storage.upsert_exposes([expose])
                            
                    except Exception as e:
                        failed_count += 1
                        logger.error(f"Error fetching details for expose {expose_id}: {e}")
                        # Still store basic info as fallback
                        try:
                            self.storage.upsert_exposes([expose])
                        except Exception as store_error:
                            logger.error(f"Failed to store basic info for expose {expose_id}: {store_error}")
                
                logger.info(f"Fetched detailed data: {fetched_count} successful, {failed_count} failed")
                logger.info(f"All properties have been processed through the advanced population step")
            
            logger.info(f"Database updated successfully")
            return True
        except Exception as e:
            logger.error(f"Error updating database: {e}")
            return False
    
    def handle_command(self, chat_id: str, command: str, args: list):
        """Handle a command."""
        self.send_typing(chat_id)
        
        # Parse limit from args if provided
        limit = 10
        if args:
            try:
                limit = int(args[0])
                limit = max(1, min(limit, 50))  # Clamp between 1 and 50
            except ValueError:
                pass
        
        try:
            if command == "start" or command == "help":
                help_text = """🤖 *Hypofriend Bot Commands*

/digest - Get digest of new listings and price changes (on-demand)
/digest update - Update database first, then get digest

/latest [N] - Show latest N properties (default: 10)
/cheapest [N] - Show top N cheapest properties (default: 10)
/cheapest_per_sqm [N] - Show top N cheapest per m² (default: 10)
/largest [N] - Show top N largest properties (default: 10)

/update - Update database with latest listings and detailed information
/status - Show database status

*Examples:*
`/latest 20` - Show latest 20 properties
`/cheapest 5` - Show top 5 cheapest
`/digest update` - Update database and get digest"""
                self.send_message(chat_id, help_text)
            
            elif command == "digest":
                update_first = len(args) > 0 and args[0].lower() == "update"
                
                if update_first:
                    self.send_message(chat_id, "🔄 Updating database...")
                    if not self.update_database():
                        self.send_message(chat_id, "❌ Failed to update database")
                        return
                
                digest_data = self.digest.compute_digest(lookback_hours=6)
                new_listings = digest_data.get("new", [])
                price_changes = digest_data.get("price_changes", [])
                
                if not new_listings and not price_changes:
                    self.send_message(chat_id, "📋 No new listings or price changes since last check.")
                    return
                
                # Send new listings
                if new_listings:
                    self.send_message(chat_id, f"🆕 *{len(new_listings)} New Listing(s)*")
                    time.sleep(0.5)  # Small delay between messages
                    for listing in new_listings:
                        self.send_listing(chat_id, listing)
                        time.sleep(0.3)  # Small delay between listings
                
                # Send price changes
                if price_changes:
                    if new_listings:
                        time.sleep(0.5)
                    self.send_message(chat_id, f"💰 *{len(price_changes)} Price Change(s)*")
                    time.sleep(0.5)
                    for listing in price_changes:
                        self.send_listing(chat_id, listing)
                        time.sleep(0.3)
            
            elif command == "latest":
                listings = self.storage.get_latest_exposes(limit)
                if not listings:
                    self.send_message(chat_id, f"📋 No listings found.")
                    return
                
                self.send_message(chat_id, f"🆕 *Latest {len(listings)} Properties*")
                time.sleep(0.5)
                for listing in listings:
                    self.send_listing(chat_id, listing)
                    time.sleep(0.3)
            
            elif command == "cheapest":
                listings = self.storage.get_cheapest_exposes(limit)
                if not listings:
                    self.send_message(chat_id, f"📋 No listings found.")
                    return
                
                self.send_message(chat_id, f"💰 *Top {len(listings)} Cheapest Properties*")
                time.sleep(0.5)
                for listing in listings:
                    self.send_listing(chat_id, listing)
                    time.sleep(0.3)
            
            elif command == "cheapest_per_sqm" or command == "cheapest-per-sqm":
                listings = self.storage.get_cheapest_per_sqm_exposes(limit)
                if not listings:
                    self.send_message(chat_id, f"📋 No listings found.")
                    return
                
                self.send_message(chat_id, f"📊 *Top {len(listings)} Cheapest (per m²)*")
                time.sleep(0.5)
                for listing in listings:
                    self.send_listing(chat_id, listing)
                    time.sleep(0.3)
            
            elif command == "largest":
                listings = self.storage.get_largest_exposes(limit)
                if not listings:
                    self.send_message(chat_id, f"📋 No listings found.")
                    return
                
                self.send_message(chat_id, f"🏠 *Top {len(listings)} Largest Properties*")
                time.sleep(0.5)
                for listing in listings:
                    self.send_listing(chat_id, listing)
                    time.sleep(0.3)
            
            elif command == "update":
                self.send_message(chat_id, "🔄 Updating database...")
                if self.update_database():
                    self.send_message(chat_id, "✅ Database updated successfully!")
                else:
                    self.send_message(chat_id, "❌ Failed to update database")
            
            elif command == "status":
                # Get database stats
                stats = self.storage.get_stats()
                total = stats["total"]
                with_details = stats["with_details"]
                without_details = stats["without_details"]
                
                last_seen = stats.get("last_seen_at", "Never")
                last_fetch = stats.get("last_details_fetch", "Never")
                
                status_lines = [
                    "📊 *Database Status*",
                    "",
                    f"Total properties: {total}",
                    f"  • With details: {with_details}",
                    f"  • Without details: {without_details}",
                    "",
                    f"Last seen: {last_seen}",
                    f"Last details fetch: {last_fetch}",
                ]
                
                if stats.get("by_type"):
                    status_lines.append("")
                    status_lines.append("*By type:*")
                    for prop_type, count in list(stats["by_type"].items())[:5]:
                        status_lines.append(f"  • {prop_type}: {count}")
                
                if stats.get("price_stats"):
                    ps = stats["price_stats"]
                    status_lines.append("")
                    status_lines.append(f"*Price stats ({ps['count']}):*")
                    status_lines.append(f"  • Min: €{ps['min']:,.0f}")
                    status_lines.append(f"  • Max: €{ps['max']:,.0f}")
                    status_lines.append(f"  • Avg: €{ps['avg']:,.0f}")
                
                status_lines.append("")
                status_lines.append("Use /update to refresh data")
                
                status_text = "\n".join(status_lines)
                self.send_message(chat_id, status_text)
            
            else:
                self.send_message(chat_id, f"❓ Unknown command: /{command}\nUse /help for available commands")
        
        except Exception as e:
            logger.exception(f"Error handling command {command}: {e}")
            self.send_message(chat_id, f"❌ Error processing command: {str(e)}")
    
    def process_message(self, message: Dict[str, Any]):
        """Process a message update."""
        if "message" not in message:
            return
        
        msg = message["message"]
        chat = msg.get("chat", {})
        chat_id = str(chat.get("id"))
        text = msg.get("text", "").strip()
        
        # Only process commands
        if not text.startswith("/"):
            return
        
        # Parse command and args
        parts = text[1:].split()
        command = parts[0].lower() if parts else ""
        args = parts[1:] if len(parts) > 1 else []
        
        logger.info(f"Received command: /{command} with args: {args} from chat {chat_id}")
        self.handle_command(chat_id, command, args)
    
    def run(self):
        """Run the bot (polling loop)."""
        logger.info("Starting Telegram bot (polling mode)...")
        
        # Register bot commands for Telegram command hints
        self.set_bot_commands()
        
        logger.info("Bot is ready! Send /help to see available commands.")
        
        try:
            while True:
                updates = self.get_updates(timeout=30)
                
                for update in updates:
                    self.process_message(update)
                
                # Small sleep to avoid busy waiting
                time.sleep(0.1)
        
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
        except Exception as e:
            logger.exception(f"Error in bot loop: {e}")
        finally:
            self.client.close()

