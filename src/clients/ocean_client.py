import logging
import requests
from typing import List
from src.models.company import Company
from src.utils.retry import api_retry_decorator

logger = logging.getLogger("outreach.ocean_client")

class OceanClient:
    def __init__(self, api_key: str, api_url: str):
        self.api_key = api_key
        self.api_url = api_url

    @api_retry_decorator
    def find_lookalikes(self, seed_domain: str, size: int = 50) -> List[Company]:
        """Discovers lookalike companies for a seed domain."""
        headers = {
            "X-Api-Token": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        payload = {
            "companiesFilters": {
                "lookalikeDomains": [seed_domain]
            },
            "size": size
        }

        logger.info(f"Searching Ocean.io for lookalikes of {seed_domain} (limit: {size})")
        
        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=15.0
            )
            
            # Handle rate-limiting or server errors
            if response.status_code == 429:
                logger.warning("Ocean.io rate limit (429) hit. Backing off...")
                response.raise_for_status()
            elif response.status_code == 401 or response.status_code == 403:
                logger.error("Authentication failure with Ocean.io. Check OCEAN_API_KEY.")
                response.raise_for_status()
            
            response.raise_for_status()
            data = response.json()
            
            # Extract company records from Ocean.io v3 response
            # v3 response format: {"companies": [{"company": {...}, "relevance": "A"}, ...], ...}
            raw_list = []
            if isinstance(data, list):
                raw_list = data
            elif isinstance(data, dict):
                for key in ["companies", "results", "data", "items"]:
                    if key in data and isinstance(data[key], list):
                        raw_list = data[key]
                        break
                else:
                    if "domain" in data or "name" in data or "company_name" in data:
                        raw_list = [data]

            # Unwrap nested {"company": {...}} wrapper if present (v3 format)
            company_list = []
            for entry in raw_list:
                if isinstance(entry, dict) and "company" in entry and isinstance(entry["company"], dict):
                    company_list.append(entry["company"])
                elif isinstance(entry, dict):
                    company_list.append(entry)

            companies = []
            for item in company_list:
                try:
                    # Map employeeCountLinkedin / employeeCountOcean if needed
                    if "employeeCount" not in item:
                        item["employeeCount"] = item.get("employeeCountLinkedin") or item.get("employeeCountOcean")
                    # Map industryCategories / linkedinIndustry to industries if needed
                    if "industries" not in item:
                        item["industries"] = item.get("industryCategories") or item.get("linkedinIndustry")
                    # Validate and clean with Pydantic
                    comp = Company(**item)
                    # Skip the seed domain itself from lookalikes
                    if comp.domain != seed_domain.lower().strip():
                        companies.append(comp)
                except Exception as ve:
                    logger.warning(f"Failed to parse company record {item}: {ve}")
                    
            logger.info(f"Discovered {len(companies)} lookalike companies from Ocean.io")
            return companies

        except requests.RequestException as e:
            logger.error(f"Ocean.io request failed: {e}")
            raise
