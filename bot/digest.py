"""Digest computation for new listings and price changes."""
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any

from bot.storage import Storage

logger = logging.getLogger(__name__)


class Digest:
    """Compute digest of new listings and price changes."""
    
    def __init__(self, storage: Storage):
        """
        Initialize digest with storage.
        
        Args:
            storage: Storage instance for database access
        """
        self.storage = storage
    
    def compute_digest(self, lookback_hours: int = 6) -> Dict[str, List[Dict[str, Any]]]:
        """
        Compute digest of new listings and price changes.
        
        Args:
            lookback_hours: Hours to look back for changes (default: 6)
            
        Returns:
            Dictionary with 'new' and 'price_changes' lists
        """
        # Get the last run time, or use lookback window
        last_run = self.storage.get_last_run_time()
        
        if last_run:
            since = last_run
        else:
            # First run - use lookback window
            since = datetime.utcnow() - timedelta(hours=lookback_hours)
        
        logger.info(f"Computing digest since {since}")
        
        new_listings = self.storage.get_new_since(since)
        price_changes = self.storage.get_price_changes_since(since)
        
        logger.info(f"Found {len(new_listings)} new listings and {len(price_changes)} price changes")
        
        return {
            "new": new_listings,
            "price_changes": price_changes
        }
    
    def format_digest_message(self, digest: Dict[str, List[Dict[str, Any]]]) -> str:
        """
        Format digest into a Telegram message.
        
        Args:
            digest: Digest dictionary with 'new' and 'price_changes'
            
        Returns:
            Formatted message string
        """
        lines = []
        
        new_listings = digest["new"]
        price_changes = digest["price_changes"]
        
        if not new_listings and not price_changes:
            return "📋 No new listings or price changes since last check."
        
        # Section A: New listings
        if new_listings:
            lines.append("🆕 *New Listings*")
            lines.append("")
            
            for listing in new_listings:
                title = listing.get("title", "Untitled")
                price = listing.get("price")
                address = listing.get("address") or listing.get("location") or ""
                rooms = listing.get("rooms")
                area = listing.get("area") or listing.get("livingArea") or listing.get("size")
                url = listing.get("url") or listing.get("link") or ""
                
                price_str = f"€{price:,.0f}" if price else "Price not available"
                rooms_str = f"{rooms} rooms" if rooms else ""
                area_str = f"{area:.0f} m²" if area else ""
                
                details = [price_str]
                if rooms_str:
                    details.append(rooms_str)
                if area_str:
                    details.append(area_str)
                
                line = f"• *{title}*"
                if details:
                    line += f"\n  {', '.join(details)}"
                if address:
                    line += f"\n  📍 {address}"
                if url:
                    line += f"\n  🔗 {url}"
                
                lines.append(line)
                lines.append("")
        
        # Section B: Price changes
        if price_changes:
            if new_listings:
                lines.append("---")
                lines.append("")
            
            lines.append("💰 *Price Changes*")
            lines.append("")
            
            for listing in price_changes:
                title = listing.get("title", "Untitled")
                old_price = listing.get("last_price")
                new_price = listing.get("price")
                address = listing.get("address") or listing.get("location") or ""
                url = listing.get("url") or listing.get("link") or ""
                
                if old_price and new_price:
                    diff = new_price - old_price
                    diff_pct = (diff / old_price) * 100
                    direction = "📈" if diff > 0 else "📉"
                    
                    line = f"• *{title}* {direction}"
                    line += f"\n  €{old_price:,.0f} → €{new_price:,.0f}"
                    if diff != 0:
                        sign = "+" if diff > 0 else ""
                        line += f" ({sign}{diff_pct:.1f}%)"
                    
                    if address:
                        line += f"\n  📍 {address}"
                    if url:
                        line += f"\n  🔗 {url}"
                    
                    lines.append(line)
                    lines.append("")
        
        return "\n".join(lines)
    
    def format_listings_message(self, listings: List[Dict[str, Any]], title: str, show_price_per_sqm: bool = False) -> str:
        """
        Format a list of listings into a Telegram message.
        
        Args:
            listings: List of listing dictionaries
            title: Section title
            show_price_per_sqm: Whether to show price per square meter
            
        Returns:
            Formatted message string
        """
        if not listings:
            return f"📋 No listings found for {title.lower()}."
        
        lines = [f"*{title}*", ""]
        
        for idx, listing in enumerate(listings, 1):
            title_text = listing.get("title", "Untitled")
            price = listing.get("price")
            address = listing.get("address") or listing.get("location") or ""
            rooms = listing.get("rooms")
            area = listing.get("area") or listing.get("livingArea") or listing.get("size")
            url = listing.get("url") or listing.get("link") or ""
            price_per_sqm = listing.get("price_per_sqm")
            
            details = []
            if price:
                details.append(f"€{price:,.0f}")
            if rooms:
                details.append(f"{rooms} rooms")
            if area:
                details.append(f"{area:.0f} m²")
            if show_price_per_sqm and price_per_sqm:
                details.append(f"€{price_per_sqm:,.0f}/m²")
            
            line = f"{idx}. *{title_text}*"
            if details:
                line += f"\n   {', '.join(details)}"
            if address:
                line += f"\n   📍 {address}"
            if url:
                line += f"\n   🔗 {url}"
            
            lines.append(line)
            lines.append("")
        
        return "\n".join(lines)
    
    def format_latest_exposes(self, limit: int = 10) -> str:
        """Format latest exposes message."""
        listings = self.storage.get_latest_exposes(limit)
        return self.format_listings_message(listings, f"🆕 Latest {limit} Properties")
    
    def format_cheapest_exposes(self, limit: int = 10) -> str:
        """Format cheapest exposes message."""
        listings = self.storage.get_cheapest_exposes(limit)
        return self.format_listings_message(listings, f"💰 Top {limit} Cheapest Properties")
    
    def format_cheapest_per_sqm_exposes(self, limit: int = 10) -> str:
        """Format cheapest per square meter exposes message."""
        listings = self.storage.get_cheapest_per_sqm_exposes(limit)
        return self.format_listings_message(listings, f"📊 Top {limit} Cheapest (per m²)", show_price_per_sqm=True)
    
    def format_largest_exposes(self, limit: int = 10) -> str:
        """Format largest exposes message."""
        listings = self.storage.get_largest_exposes(limit)
        return self.format_listings_message(listings, f"🏠 Top {limit} Largest Properties")

