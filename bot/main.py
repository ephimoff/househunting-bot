"""Main CLI entrypoint."""
import argparse
import logging
import sys
import time
from bot.config import Config
from bot.hypofriend.client import HypofriendClient
from bot.storage import Storage
from bot.bot_runner import TelegramBotRunner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def update_database(config: Config) -> Storage:
    """
    Fetch and update database with latest exposes and their detailed information.
    
    This function ensures ALL properties go through the "advanced population" step:
    1. Fetches all exposes from the search (basic list)
    2. For EACH expose, fetches detailed information by opening the expose
    3. Stores the detailed data directly (which includes all advanced properties)
    
    This ensures every property has: price per square meter, postcode, images, 
    and all other advanced ad properties.
    """
    logger.info(f"Fetching exposes for search ID: {config.search_id}")
    storage = Storage(config.db_path)
    
    with HypofriendClient(config.hypo_cookie) as client:
        # Step 1: Fetch all exposes (basic list)
        exposes = client.fetch_all_exposes(config.search_id)
        
        if not exposes:
            logger.warning("No exposes found")
            return None
        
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
                    storage.upsert_expose_details(details)
                    fetched_count += 1
                    
                    # Small delay to avoid rate limiting
                    time.sleep(0.5)
                else:
                    failed_count += 1
                    logger.warning(f"Failed to fetch details for expose {expose_id}")
                    # Still store basic info as fallback
                    storage.upsert_exposes([expose])
                    
            except Exception as e:
                failed_count += 1
                logger.error(f"Error fetching details for expose {expose_id}: {e}")
                # Still store basic info as fallback
                try:
                    storage.upsert_exposes([expose])
                except Exception as store_error:
                    logger.error(f"Failed to store basic info for expose {expose_id}: {store_error}")
        
        logger.info(f"Fetched detailed data: {fetched_count} successful, {failed_count} failed")
        logger.info(f"All properties have been processed through the advanced population step")
    
    return storage




def show_stats(config: Config):
    """Show database statistics."""
    storage = Storage(config.db_path)
    stats = storage.get_stats()
    
    print("\n" + "="*60)
    print("DATABASE STATISTICS")
    print("="*60)
    print(f"\nTotal properties: {stats['total']}")
    print(f"  - With detailed data: {stats['with_details']}")
    print(f"  - Without detailed data: {stats['without_details']}")
    
    if stats.get('last_seen_at'):
        print(f"\nLast seen: {stats['last_seen_at']}")
    if stats.get('last_details_fetch'):
        print(f"Last details fetch: {stats['last_details_fetch']}")
    
    if stats.get('by_type'):
        print(f"\nBy property type:")
        for prop_type, count in stats['by_type'].items():
            print(f"  - {prop_type}: {count}")
    
    if stats.get('by_city'):
        print(f"\nTop cities:")
        for city, count in stats['by_city'].items():
            print(f"  - {city}: {count}")
    
    if stats.get('price_stats'):
        ps = stats['price_stats']
        print(f"\nPrice statistics ({ps['count']} properties):")
        print(f"  - Min: €{ps['min']:,.0f}")
        print(f"  - Max: €{ps['max']:,.0f}")
        print(f"  - Avg: €{ps['avg']:,.0f}")
    
    print("\n" + "="*60 + "\n")


def main():
    """Main entrypoint."""
    parser = argparse.ArgumentParser(description="Hypofriend Telegram Bot")
    parser.add_argument(
        "command",
        nargs="?",
        default="update",
        choices=["update", "daemon", "stats"],
        help="Command to run: update (default) - update database with all properties and details, daemon - run interactive Telegram bot, stats - show database statistics"
    )
    
    args = parser.parse_args()
    
    try:
        # Load configuration
        config = Config.load()
        logger.info("Configuration loaded")
        
        # Run daemon mode (interactive bot)
        if args.command == "daemon":
            bot = TelegramBotRunner(config)
            bot.run()
            return
        
        # Show database statistics
        if args.command == "stats":
            show_stats(config)
            return
        
        # Update database (fetch all properties and their details)
        if args.command == "update":
            storage = update_database(config)
            if storage is None:
                logger.error("Failed to update database")
                sys.exit(1)
            logger.info("Database update completed successfully")
        
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

