"""SQLite storage for property listings."""
import sqlite3
import logging
import json
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class Storage:
    """SQLite storage for property listings."""
    
    def __init__(self, db_path: str):
        """
        Initialize storage with database path.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
    
    def _init_schema(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            # Create table with basic columns
            conn.execute("""
                CREATE TABLE IF NOT EXISTS exposes (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    price REAL,
                    address TEXT,
                    rooms INTEGER,
                    area REAL,
                    url TEXT,
                    image_url TEXT,
                    first_seen_at TIMESTAMP NOT NULL,
                    last_seen_at TIMESTAMP NOT NULL,
                    last_price REAL
                )
            """)
            
            # Add new columns for detailed expose data
            # Use a list of (column_name, column_type) tuples for easier management
            new_columns = [
                ("property_type", "TEXT"),
                ("price_per_sqm", "REAL"),
                ("raw_price_per_sqm", "REAL"),
                ("energy_class", "TEXT"),
                ("verified_listing", "INTEGER"),  # Boolean as INTEGER
                ("space", "REAL"),  # Alternative to area
                ("broker_fee", "TEXT"),
                ("building_year", "INTEGER"),
                ("city", "TEXT"),
                ("quarter", "TEXT"),
                ("post_code", "TEXT"),
                ("street", "TEXT"),
                ("house_number", "TEXT"),
                ("images", "TEXT"),  # JSON array
                ("provider", "TEXT"),
                ("provider_company", "TEXT"),
                ("provider_email", "TEXT"),
                ("provider_id", "TEXT"),
                ("provider_technical_name", "TEXT"),
                ("expose_missing", "INTEGER"),  # Boolean
                ("publish_date", "TEXT"),  # ISO format string
                ("geo_lat", "REAL"),
                ("geo_lng", "REAL"),
                ("cell_phone_number", "TEXT"),
                ("phone_number", "TEXT"),
                ("link_to_detail", "TEXT"),
                ("owner_company", "TEXT"),
                ("property_owner_last_name", "TEXT"),
                ("title_description", "TEXT"),  # JSON array
                ("title_image_present", "INTEGER"),  # Boolean
                ("title_image", "TEXT"),
                ("occupied", "TEXT"),
                ("has_balcony", "INTEGER"),  # Boolean
                ("floor", "INTEGER"),
                ("top_floor", "INTEGER"),  # Boolean
                ("ground_floor", "INTEGER"),  # Boolean
                ("details_fetched_at", "TIMESTAMP"),  # When detailed data was last fetched
            ]
            
            # Add columns if they don't exist
            for column_name, column_type in new_columns:
                try:
                    conn.execute(f"ALTER TABLE exposes ADD COLUMN {column_name} {column_type}")
                except sqlite3.OperationalError:
                    pass  # Column already exists
            
            # Create indexes
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_last_seen_at 
                ON exposes(last_seen_at)
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_details_fetched_at 
                ON exposes(details_fetched_at)
            """)
            
            conn.commit()
            logger.info(f"Database schema initialized at {self.db_path}")
    
    def upsert_exposes(self, exposes: List[Dict[str, Any]]):
        """
        Upsert exposes into the database.
        
        Args:
            exposes: List of expose dictionaries from API
        """
        now = datetime.utcnow()
        now_str = now.isoformat()
        
        with sqlite3.connect(self.db_path) as conn:
            for expose in exposes:
                expose_id = expose.get("id")
                if not expose_id:
                    logger.warning(f"Skipping expose without ID: {expose}")
                    continue
                
                # Check if this expose already exists
                cursor = conn.execute(
                    "SELECT first_seen_at, price, last_price FROM exposes WHERE id = ?",
                    (expose_id,)
                )
                existing = cursor.fetchone()
                
                price = self._parse_price(expose.get("price"))
                # Extract area from title if not provided directly
                area = self._parse_float(expose.get("area") or expose.get("livingArea") or expose.get("size"))
                if not area:
                    area = self._extract_area_from_title(expose.get("title", ""))
                
                if existing:
                    # Update existing record
                    first_seen_at = existing[0]
                    current_price = existing[1]
                    current_last_price = existing[2]
                    
                    # If price changed, update last_price to the previous price
                    # Otherwise keep last_price as is
                    if price is not None and current_price is not None:
                        price_changed = abs(price - current_price) > 0.01
                        if price_changed:
                            # Price changed: last_price becomes the old current_price
                            new_last_price = current_price
                        else:
                            # Price unchanged: keep existing last_price
                            new_last_price = current_last_price if current_last_price else price
                    else:
                        # One or both prices are None, keep existing last_price or use current price
                        new_last_price = current_last_price if current_last_price else price
                    
                    conn.execute("""
                        UPDATE exposes 
                        SET title = ?,
                            price = ?,
                            address = ?,
                            rooms = ?,
                            area = ?,
                            url = ?,
                            image_url = ?,
                            last_seen_at = ?,
                            last_price = ?
                        WHERE id = ?
                    """, (
                        expose.get("title"),
                        price,
                        expose.get("address") or expose.get("location") or None,
                        self._parse_int(expose.get("rooms")),
                        area,
                        expose.get("url") or expose.get("link") or None,
                        expose.get("imageUrl") or expose.get("image") or expose.get("image_url") or None,
                        now_str,
                        new_last_price,
                        expose_id
                    ))
                else:
                    # Insert new record
                    conn.execute("""
                        INSERT INTO exposes (
                            id, title, price, address, rooms, area, url, image_url,
                            first_seen_at, last_seen_at, last_price
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        expose_id,
                        expose.get("title"),
                        price,
                        expose.get("address") or expose.get("location") or None,
                        self._parse_int(expose.get("rooms")),
                        area,
                        expose.get("url") or expose.get("link") or None,
                        expose.get("imageUrl") or expose.get("image") or expose.get("image_url") or None,
                        now_str,
                        now_str,
                        price
                    ))
            
            conn.commit()
            logger.info(f"Upserted {len(exposes)} exposes")
    
    def upsert_expose_details(self, expose: Dict[str, Any]) -> bool:
        """
        Upsert detailed expose information into the database.
        
        Args:
            expose: Detailed expose dictionary from fetch_expose_details
            
        Returns:
            True if successful, False otherwise
        """
        expose_id = expose.get("id")
        if not expose_id:
            logger.warning("Cannot upsert expose details without ID")
            return False
        
        now = datetime.utcnow()
        now_str = now.isoformat()
        
        # Parse price
        price = self._parse_price(expose.get("price"))
        
        # Parse area (prefer space, fallback to area)
        area = self._parse_float(expose.get("space") or expose.get("area"))
        
        # Parse price per sqm
        raw_price_per_sqm = self._parse_float(expose.get("rawPricePerSqm"))
        price_per_sqm = self._parse_price(expose.get("pricePerSqm"))
        
        # Build address from components
        street = expose.get("street", "")
        house_number = expose.get("houseNumber", "")
        post_code = expose.get("postCode", "")
        city = expose.get("city", "")
        quarter = expose.get("quarter", "")
        
        address_parts = []
        if street:
            street_full = f"{street} {house_number}".strip()
            address_parts.append(street_full)
        if post_code and city:
            address_parts.append(f"{post_code} {city}")
        elif city:
            address_parts.append(city)
        if quarter and quarter != city:
            address_parts.append(f"({quarter})")
        
        address = ", ".join(address_parts) if address_parts else None
        
        # Get geo coordinates
        geo = expose.get("geo", {})
        geo_lat = self._parse_float(geo.get("lat")) if geo else None
        geo_lng = self._parse_float(geo.get("lng")) if geo else None
        
        # Convert arrays/objects to JSON strings
        images = expose.get("images", [])
        images_json = json.dumps(images) if images else None
        
        title_description = expose.get("titleDescription", [])
        title_description_json = json.dumps(title_description) if title_description else None
        
        # Get first image as image_url if available
        image_url = images[0] if images else expose.get("titleImage") or None
        
        # Build URL
        url = expose.get("linkToDetail") or expose.get("url") or expose.get("link")
        if not url and expose_id:
            url = f"https://hypofriend.de/en/account/property-search/expose-{expose_id}?From=List+Card"
        
        with sqlite3.connect(self.db_path) as conn:
            # Check if expose exists
            cursor = conn.execute("SELECT id FROM exposes WHERE id = ?", (expose_id,))
            exists = cursor.fetchone() is not None
            
            if exists:
                # Update existing record with detailed data
                conn.execute("""
                    UPDATE exposes 
                    SET title = ?,
                        price = ?,
                        address = ?,
                        rooms = ?,
                        area = ?,
                        url = ?,
                        image_url = ?,
                        property_type = ?,
                        price_per_sqm = ?,
                        raw_price_per_sqm = ?,
                        energy_class = ?,
                        verified_listing = ?,
                        space = ?,
                        broker_fee = ?,
                        building_year = ?,
                        city = ?,
                        quarter = ?,
                        post_code = ?,
                        street = ?,
                        house_number = ?,
                        images = ?,
                        provider = ?,
                        provider_company = ?,
                        provider_email = ?,
                        provider_id = ?,
                        provider_technical_name = ?,
                        expose_missing = ?,
                        publish_date = ?,
                        geo_lat = ?,
                        geo_lng = ?,
                        cell_phone_number = ?,
                        phone_number = ?,
                        link_to_detail = ?,
                        owner_company = ?,
                        property_owner_last_name = ?,
                        title_description = ?,
                        title_image_present = ?,
                        title_image = ?,
                        occupied = ?,
                        has_balcony = ?,
                        floor = ?,
                        top_floor = ?,
                        ground_floor = ?,
                        details_fetched_at = ?,
                        last_seen_at = ?
                    WHERE id = ?
                """, (
                    expose.get("title"),
                    price,
                    address,
                    self._parse_int(expose.get("rooms")),
                    area,
                    url,
                    image_url,
                    expose.get("propertyType"),
                    price_per_sqm,
                    raw_price_per_sqm,
                    expose.get("energyClass"),
                    1 if expose.get("verifiedListing") else 0,
                    area,  # space
                    expose.get("brokerFee"),
                    self._parse_int(expose.get("buildingYear")),
                    city,
                    quarter,
                    post_code,
                    street,
                    house_number,
                    images_json,
                    expose.get("provider"),
                    expose.get("providerCompany"),
                    expose.get("providerEmail"),
                    expose.get("providerId"),
                    expose.get("providerTechnicalName"),
                    1 if expose.get("exposeMissing") else 0,
                    expose.get("publishDate"),
                    geo_lat,
                    geo_lng,
                    expose.get("cellPhoneNumber"),
                    expose.get("phoneNumber"),
                    expose.get("linkToDetail"),
                    expose.get("ownerCompany"),
                    expose.get("propertyOwnerLastName"),
                    title_description_json,
                    1 if expose.get("titleImagePresent") else 0,
                    expose.get("titleImage"),
                    expose.get("occupied"),
                    1 if expose.get("hasBalcony") else 0,
                    self._parse_int(expose.get("floor")),
                    1 if expose.get("topFloor") else 0,
                    1 if expose.get("groundFloor") else 0,
                    now_str,
                    now_str,
                    expose_id
                ))
            else:
                # Insert new record with detailed data
                # First, set first_seen_at and last_seen_at
                conn.execute("""
                    INSERT INTO exposes (
                        id, title, price, address, rooms, area, url, image_url,
                        first_seen_at, last_seen_at, last_price,
                        property_type, price_per_sqm, raw_price_per_sqm, energy_class,
                        verified_listing, space, broker_fee, building_year,
                        city, quarter, post_code, street, house_number,
                        images, provider, provider_company, provider_email,
                        provider_id, provider_technical_name, expose_missing,
                        publish_date, geo_lat, geo_lng,
                        cell_phone_number, phone_number, link_to_detail,
                        owner_company, property_owner_last_name, title_description,
                        title_image_present, title_image, occupied,
                        has_balcony, floor, top_floor, ground_floor,
                        details_fetched_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    expose_id,
                    expose.get("title"),
                    price,
                    address,
                    self._parse_int(expose.get("rooms")),
                    area,
                    url,
                    image_url,
                    now_str,
                    now_str,
                    price,
                    expose.get("propertyType"),
                    price_per_sqm,
                    raw_price_per_sqm,
                    expose.get("energyClass"),
                    1 if expose.get("verifiedListing") else 0,
                    area,
                    expose.get("brokerFee"),
                    self._parse_int(expose.get("buildingYear")),
                    city,
                    quarter,
                    post_code,
                    street,
                    house_number,
                    images_json,
                    expose.get("provider"),
                    expose.get("providerCompany"),
                    expose.get("providerEmail"),
                    expose.get("providerId"),
                    expose.get("providerTechnicalName"),
                    1 if expose.get("exposeMissing") else 0,
                    expose.get("publishDate"),
                    geo_lat,
                    geo_lng,
                    expose.get("cellPhoneNumber"),
                    expose.get("phoneNumber"),
                    expose.get("linkToDetail"),
                    expose.get("ownerCompany"),
                    expose.get("propertyOwnerLastName"),
                    title_description_json,
                    1 if expose.get("titleImagePresent") else 0,
                    expose.get("titleImage"),
                    expose.get("occupied"),
                    1 if expose.get("hasBalcony") else 0,
                    self._parse_int(expose.get("floor")),
                    1 if expose.get("topFloor") else 0,
                    1 if expose.get("groundFloor") else 0,
                    now_str
                ))
            
            conn.commit()
            logger.debug(f"Upserted detailed data for expose {expose_id}")
            return True
    
    def get_exposes_without_details(self, limit: Optional[int] = None) -> List[str]:
        """
        Get expose IDs that don't have detailed data fetched yet.
        
        Args:
            limit: Optional limit on number of IDs to return
            
        Returns:
            List of expose IDs
        """
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT id FROM exposes 
                WHERE details_fetched_at IS NULL
                ORDER BY first_seen_at ASC
            """
            if limit:
                query += f" LIMIT {limit}"
            
            cursor = conn.execute(query)
            return [row[0] for row in cursor.fetchall()]
    
    def get_new_since(self, since: datetime) -> List[Dict[str, Any]]:
        """
        Get exposes first seen after the given timestamp.
        
        Args:
            since: Timestamp to compare against
            
        Returns:
            List of expose dictionaries
        """
        since_str = since.isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT * FROM exposes 
                WHERE first_seen_at > ?
                ORDER BY first_seen_at DESC
            """, (since_str,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_price_changes_since(self, since: datetime) -> List[Dict[str, Any]]:
        """
        Get exposes with price changes since the given timestamp.
        Only returns exposes where last_seen_at > since AND price != last_price.
        
        Args:
            since: Timestamp to compare against
            
        Returns:
            List of expose dictionaries with price changes
        """
        since_str = since.isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT * FROM exposes 
                WHERE last_seen_at > ?
                  AND price IS NOT NULL
                  AND last_price IS NOT NULL
                  AND ABS(price - last_price) > 0.01
                ORDER BY last_seen_at DESC
            """, (since_str,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_last_run_time(self) -> Optional[datetime]:
        """
        Get the timestamp of the most recent expose update.
        
        Returns:
            Most recent last_seen_at timestamp, or None if no data
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
                SELECT MAX(last_seen_at) FROM exposes
            """)
            result = cursor.fetchone()[0]
            
            if result:
                return datetime.fromisoformat(result)
            return None
    
    def get_latest_exposes(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get the latest exposes by publish date.
        
        Args:
            limit: Number of exposes to return
            
        Returns:
            List of expose dictionaries ordered by publish_date DESC (most recent first)
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT * FROM exposes 
                WHERE publish_date IS NOT NULL
                ORDER BY publish_date DESC
                LIMIT ?
            """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_cheapest_exposes(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get the cheapest exposes by price.
        
        Args:
            limit: Number of exposes to return
            
        Returns:
            List of expose dictionaries ordered by price ASC
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT * FROM exposes 
                WHERE price IS NOT NULL
                ORDER BY price ASC
                LIMIT ?
            """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_cheapest_per_sqm_exposes(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get the cheapest exposes by price per square meter.
        
        Args:
            limit: Number of exposes to return
            
        Returns:
            List of expose dictionaries ordered by price per sqm ASC (cheapest first)
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT *, 
                       COALESCE(
                           raw_price_per_sqm,
                           CASE 
                               WHEN COALESCE(space, area) IS NOT NULL 
                                    AND COALESCE(space, area) > 0 
                                    AND price IS NOT NULL
                               THEN price / COALESCE(space, area)
                               ELSE NULL 
                           END
                       ) as calculated_price_per_sqm
                FROM exposes 
                WHERE price IS NOT NULL 
                  AND COALESCE(space, area) IS NOT NULL 
                  AND COALESCE(space, area) > 0
                ORDER BY calculated_price_per_sqm ASC
                LIMIT ?
            """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_largest_exposes(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get the largest exposes by area (preferring space field, falling back to area).
        
        Args:
            limit: Number of exposes to return
            
        Returns:
            List of expose dictionaries ordered by size DESC (largest first)
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT *, 
                       COALESCE(space, area) as combined_area
                FROM exposes 
                WHERE COALESCE(space, area) IS NOT NULL
                ORDER BY combined_area DESC
                LIMIT ?
            """, (limit,))
            
            return [dict(row) for row in cursor.fetchall()]
    
    def get_total_count(self) -> int:
        """
        Get total number of exposes in database.
        
        Returns:
            Total count of exposes
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM exposes")
            return cursor.fetchone()[0]
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with various statistics
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            stats = {}
            
            # Total count
            cursor = conn.execute("SELECT COUNT(*) as count FROM exposes")
            stats["total"] = cursor.fetchone()["count"]
            
            # Count with detailed data
            cursor = conn.execute("SELECT COUNT(*) as count FROM exposes WHERE details_fetched_at IS NOT NULL")
            stats["with_details"] = cursor.fetchone()["count"]
            
            # Count without detailed data
            cursor = conn.execute("SELECT COUNT(*) as count FROM exposes WHERE details_fetched_at IS NULL")
            stats["without_details"] = cursor.fetchone()["count"]
            
            # Last update time
            cursor = conn.execute("SELECT MAX(last_seen_at) as last_seen FROM exposes")
            last_seen = cursor.fetchone()["last_seen"]
            stats["last_seen_at"] = last_seen
            
            # Last details fetch time
            cursor = conn.execute("SELECT MAX(details_fetched_at) as last_fetch FROM exposes")
            last_fetch = cursor.fetchone()["last_fetch"]
            stats["last_details_fetch"] = last_fetch
            
            # Count by property type
            cursor = conn.execute("""
                SELECT property_type, COUNT(*) as count 
                FROM exposes 
                WHERE property_type IS NOT NULL
                GROUP BY property_type
                ORDER BY count DESC
            """)
            stats["by_type"] = {row["property_type"]: row["count"] for row in cursor.fetchall()}
            
            # Count by city
            cursor = conn.execute("""
                SELECT city, COUNT(*) as count 
                FROM exposes 
                WHERE city IS NOT NULL
                GROUP BY city
                ORDER BY count DESC
                LIMIT 10
            """)
            stats["by_city"] = {row["city"]: row["count"] for row in cursor.fetchall()}
            
            # Price statistics
            cursor = conn.execute("""
                SELECT 
                    COUNT(*) as count,
                    MIN(price) as min_price,
                    MAX(price) as max_price,
                    AVG(price) as avg_price
                FROM exposes 
                WHERE price IS NOT NULL
            """)
            price_row = cursor.fetchone()
            if price_row["count"] > 0:
                stats["price_stats"] = {
                    "count": price_row["count"],
                    "min": price_row["min_price"],
                    "max": price_row["max_price"],
                    "avg": price_row["avg_price"]
                }
            
            return stats
    
    @staticmethod
    def _parse_price(price: Any) -> Optional[float]:
        """Parse price from various formats.
        
        Handles German format: "495.000 €" -> 495000
        """
        if price is None:
            return None
        if isinstance(price, (int, float)):
            return float(price)
        if isinstance(price, str):
            # Remove currency symbols and whitespace
            cleaned = price.replace("€", "").strip()
            # German format: dot is thousands separator, comma is decimal
            # "495.000" -> remove dots, then parse
            # "495,50" -> replace comma with dot
            if "." in cleaned and "," in cleaned:
                # Has both: "495.000,50" -> "495000.50"
                cleaned = cleaned.replace(".", "").replace(",", ".")
            elif "." in cleaned:
                # Only dots: "495.000" -> "495000" (thousands separator)
                cleaned = cleaned.replace(".", "")
            elif "," in cleaned:
                # Only comma: "495,50" -> "495.50" (decimal separator)
                cleaned = cleaned.replace(",", ".")
            try:
                return float(cleaned)
            except ValueError:
                return None
        return None
    
    @staticmethod
    def _parse_int(value: Any) -> Optional[int]:
        """Parse integer from various formats."""
        if value is None:
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, (float, str)):
            try:
                return int(float(value))
            except (ValueError, TypeError):
                return None
        return None
    
    @staticmethod
    def _parse_float(value: Any) -> Optional[float]:
        """Parse float from various formats."""
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.replace(",", "."))
            except ValueError:
                return None
        return None
    
    @staticmethod
    def _extract_area_from_title(title: str) -> Optional[float]:
        """Extract area in m² from title string.
        
        Looks for patterns like "92m²", "92 m²", "92qm", etc.
        """
        if not title:
            return None
        
        import re
        # Match patterns like: 92m², 92 m², 92qm, 92 qm, 92m2, etc.
        patterns = [
            r'(\d+(?:[.,]\d+)?)\s*m²',
            r'(\d+(?:[.,]\d+)?)\s*m2',
            r'(\d+(?:[.,]\d+)?)\s*qm',
            r'(\d+(?:[.,]\d+)?)\s*m\s*²',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                area_str = match.group(1).replace(",", ".")
                try:
                    return float(area_str)
                except ValueError:
                    continue
        
        return None

