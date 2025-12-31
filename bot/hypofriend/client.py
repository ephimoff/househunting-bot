"""Hypofriend GraphQL API client."""
import httpx
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

GRAPHQL_ENDPOINT = "https://hypofriend.de/property-search-api"


class HypofriendClient:
    """Client for Hypofriend GraphQL API."""
    
    def __init__(self, cookie: str):
        """
        Initialize the client with authentication cookie.
        
        Args:
            cookie: Cookie header value from browser session
        """
        self.cookie = cookie
        self.client = httpx.Client(
            headers={
                "Cookie": cookie,
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            },
            timeout=30.0
        )
    
    def fetch_exposes(
        self, 
        search_id: str, 
        offset: int = 0, 
        limit: int = 50
    ) -> Dict[str, Any]:
        """
        Fetch exposes (property listings) from the GraphQL API.
        
        Args:
            search_id: Saved search ID
            offset: Pagination offset
            limit: Number of results per page
            
        Returns:
            GraphQL response dictionary
            
        Raises:
            httpx.HTTPStatusError: If API request fails
        """
        query = """
        query GetExposes($id: ID!, $offset: Int!, $limit: Int!) {
          exposes(id: $id, offset: $offset, limit: $limit) {
            id
            title
            price
            rooms
          }
        }
        """
        
        variables = {
            "id": search_id,
            "offset": offset,
            "limit": limit
        }
        
        payload = {
            "query": query,
            "variables": variables
        }
        
        try:
            response = self.client.post(GRAPHQL_ENDPOINT, json=payload)
            response.raise_for_status()
            data = response.json()
            
            if "errors" in data:
                logger.error(f"GraphQL errors: {data['errors']}")
                # Log the actual response for debugging
                logger.debug(f"Full response: {data}")
                raise ValueError(f"GraphQL errors: {data['errors']}")
            
            # Log successful response structure for debugging
            if "data" in data and "exposes" in data["data"]:
                exposes = data["data"]["exposes"]
                if exposes:
                    logger.info(f"Successfully fetched {len(exposes)} exposes")
                    sample = exposes[0]
                    logger.info(f"Available fields in first expose: {list(sample.keys())}")
                    logger.info(f"Sample expose values:")
                    logger.info(f"  - id: {sample.get('id')}")
                    logger.info(f"  - title: {sample.get('title')}")
                    logger.info(f"  - price: {sample.get('price')} (type: {type(sample.get('price'))})")
                    logger.info(f"  - rooms: {sample.get('rooms')}")
                    # Log full structure to see all available fields
                    logger.info(f"Full sample expose structure: {sample}")
            
            return data
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("Authentication failed - cookie may have expired")
            raise
    
    def fetch_all_exposes(self, search_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all exposes by paginating through results.
        
        Args:
            search_id: Saved search ID
            
        Returns:
            List of all expose objects
        """
        all_exposes = []
        offset = 0
        limit = 50
        
        while True:
            logger.info(f"Fetching exposes: offset={offset}, limit={limit}")
            response = self.fetch_exposes(search_id, offset=offset, limit=limit)
            
            exposes = response.get("data", {}).get("exposes", [])
            if not exposes:
                break
            
            all_exposes.extend(exposes)
            
            # If we got fewer results than requested, we've reached the end
            if len(exposes) < limit:
                break
            
            offset += limit
        
        logger.info(f"Fetched {len(all_exposes)} total exposes")
        return all_exposes
    
    def fetch_expose_details(self, expose_id: str, lead_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Fetch detailed information for a specific expose.
        
        Args:
            expose_id: Expose ID
            lead_id: Optional lead ID (may be required for some exposes)
            
        Returns:
            Detailed expose dictionary, or None if not found
        """
        query = """
        query GetExposeDetails($id: ID!, $leadId: ID) {
          expose(id: $id, leadId: $leadId) {
            id
            propertyType
            price
            pricePerSqm
            rawPricePerSqm
            energyClass
            verifiedListing
            title
            space
            rooms
            brokerFee
            buildingYear
            city
            quarter
            postCode
            street
            houseNumber
            images
            provider
            providerCompany
            providerEmail
            providerId
            exposeMissing
            publishDate
            providerTechnicalName
            geo {
              lat
              lng
            }
            cellPhoneNumber
            linkToDetail
            ownerCompany
            phoneNumber
            propertyOwnerLastName
            titleDescription {
              position
              title
              content
            }
            titleImagePresent
            titleImage
            occupied
            hasBalcony
            floor
            topFloor
            groundFloor
          }
          meta(id: $id) {
            exposeMissing
            waitMs
          }
        }
        """
        
        variables = {"id": expose_id}
        if lead_id:
            variables["leadId"] = lead_id
        
        payload = {
            "query": query,
            "variables": variables
        }
        
        try:
            response = self.client.post(GRAPHQL_ENDPOINT, json=payload)
            response.raise_for_status()
            data = response.json()
            
            if "errors" in data:
                logger.error(f"GraphQL errors fetching expose {expose_id}: {data['errors']}")
                return None
            
            expose_data = data.get("data", {}).get("expose")
            if not expose_data:
                logger.warning(f"No expose data found for ID: {expose_id}")
                return None
            
            # Check if expose is missing
            meta = data.get("data", {}).get("meta", {})
            if meta.get("exposeMissing", False):
                logger.warning(f"Expose {expose_id} is marked as missing")
                return None
            
            return expose_data
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                logger.error("Authentication failed - cookie may have expired")
            else:
                logger.error(f"HTTP error fetching expose {expose_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error fetching expose {expose_id}: {e}")
            return None
    
    def close(self):
        """Close the HTTP client."""
        self.client.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

