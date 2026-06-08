import logging
import requests
from typing import List, Optional, Tuple
from src.models.contact import Contact
from src.utils.retry import api_retry_decorator

logger = logging.getLogger("outreach.prospeo_client")


class DailyQuotaExhaustedError(Exception):
    """Raised when the Prospeo daily API credit quota is at zero.
    This is NOT a transient error and should not be retried.
    """
    pass

class ProspeoClient:
    def __init__(self, api_key: str, api_url: str, enrich_api_url: str = "https://api.prospeo.io/enrich-person"):
        self.api_key = api_key
        self.api_url = api_url
        self.enrich_api_url = enrich_api_url

    @api_retry_decorator
    def find_decision_makers(self, domain: str) -> List[Contact]:
        """Finds decision makers for a company domain."""
        headers = {
            "X-KEY": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        # Enforce target roles / seniorities
        payload = {
            "page": 1,
            "filters": {
                "person_search": {
                    "company_domain": domain.strip()
                },
                "person_seniority": {
                    "include": ["Founder/Owner", "Director", "Partner", "Head", "Senior", "Vice President", "Manager"]
                }
            }
        }

        logger.info(f"Searching Prospeo for decision-makers at domain: {domain}")
        
        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=15.0
            )
            
            if response.status_code == 429:
                daily_left_str = response.headers.get("x-daily-request-left", None)
                daily_reset = response.headers.get("x-daily-reset-seconds", "?")
                minute_left = response.headers.get("x-minute-request-left", "?")
                if daily_left_str is not None and int(daily_left_str) == 0:
                    hrs = int(daily_reset) // 3600 if daily_reset != "?" else "?"
                    mins = (int(daily_reset) % 3600) // 60 if daily_reset != "?" else "?"
                    msg = (
                        f"Prospeo DAILY QUOTA EXHAUSTED. 0 credits remaining. "
                        f"Resets in ~{hrs}h {mins}m ({daily_reset}s). "
                        f"Stop the pipeline and try again after the quota resets."
                    )
                    logger.error(msg)
                    raise DailyQuotaExhaustedError(msg)
                logger.warning(
                    f"Prospeo rate limit (429) hit for {domain}. "
                    f"Daily credits left: {daily_left_str} (resets in {daily_reset}s). "
                    f"Minute requests left: {minute_left}. Backing off..."
                )
                response.raise_for_status()
            elif response.status_code == 401 or response.status_code == 403:
                logger.error("Authentication failure with Prospeo. Check PROSPEO_API_KEY.")
                response.raise_for_status()
                
            response.raise_for_status()
            data = response.json()

            # Prospeo returns: {"results": [{"person": {...}}, ...], ...}
            raw_list = []
            if isinstance(data, list):
                raw_list = data
            elif isinstance(data, dict):
                for key in ["results", "response", "data", "contacts", "people"]:
                    if key in data and isinstance(data[key], list):
                        raw_list = data[key]
                        break
                else:
                    if "linkedin_url" in data or "full_name" in data or "first_name" in data:
                        raw_list = [data]

            # Unwrap nested {"person": {...}} wrapper if present
            contact_list = []
            for entry in raw_list:
                if isinstance(entry, dict) and "person" in entry and isinstance(entry["person"], dict):
                    contact_list.append(entry["person"])
                elif isinstance(entry, dict):
                    contact_list.append(entry)

            contacts = []
            
            # Roles we want to target specifically:
            target_keywords = [
                "ceo", "founder", "co-founder", "cto", "cio", 
                "vp", "vice president", "head of", "head,",
                "director", "chief", "partner", "owner", "senior"
            ]

            for item in contact_list:
                try:
                    contact = Contact(**item)
                    # Filter: ensure the title matches our target keywords or is close
                    title_lower = contact.job_title.lower()
                    if any(kw in title_lower for kw in target_keywords):
                        contacts.append(contact)
                    else:
                        logger.debug(f"Skipping contact {contact.full_name} with non-target title: {contact.job_title}")
                except Exception as ve:
                    logger.warning(f"Failed to parse contact record {item}: {ve}")
                    
            logger.info(f"Found {len(contacts)} target decision-makers at {domain}")
            return contacts

        except requests.RequestException as e:
            logger.error(f"Prospeo request failed for domain {domain}: {e}")
            raise

    @api_retry_decorator
    def resolve_email(self, linkedin_url: str) -> Tuple[Optional[str], Optional[float]]:
        """Resolves a LinkedIn URL to a verified work email and returns (email, confidence_score)."""
        headers = {
            "X-KEY": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        payload = {
            "only_verified_email": True,
            "enrich_mobile": False,
            "data": {
                "linkedin_url": linkedin_url.strip()
            }
        }

        logger.info(f"Resolving work email via Prospeo for: {linkedin_url}")
        
        try:
            response = requests.post(
                self.enrich_api_url,
                json=payload,
                headers=headers,
                timeout=15.0
            )
            
            if response.status_code == 429:
                daily_left_str = response.headers.get("x-daily-request-left", None)
                daily_reset = response.headers.get("x-daily-reset-seconds", "?")
                if daily_left_str is not None and int(daily_left_str) == 0:
                    hrs = int(daily_reset) // 3600 if daily_reset != "?" else "?"
                    mins = (int(daily_reset) % 3600) // 60 if daily_reset != "?" else "?"
                    msg = (
                        f"Prospeo DAILY QUOTA EXHAUSTED during email resolution. "
                        f"Resets in ~{hrs}h {mins}m ({daily_reset}s)."
                    )
                    logger.error(msg)
                    raise DailyQuotaExhaustedError(msg)
                logger.warning(
                    f"Prospeo rate limit (429) hit for email resolution. "
                    f"Daily credits left: {daily_left_str} (resets in {daily_reset}s). Backing off..."
                )
                response.raise_for_status()
            elif response.status_code == 401 or response.status_code == 403:
                logger.error("Authentication failure with Prospeo. Check PROSPEO_API_KEY.")
                response.raise_for_status()
                
            response.raise_for_status()
            data = response.json()
            
            if data.get("error"):
                logger.warning(f"Prospeo returned error for {linkedin_url}: {data.get('message') or 'Unknown error'}")
                return None, None
                
            person = data.get("person", {})
            if not person:
                logger.info(f"No person data found in Prospeo response for {linkedin_url}")
                return None, None
                
            email_data = person.get("email")
            email_str = None
            email_status = None
            
            if isinstance(email_data, dict):
                email_str = email_data.get("email")
                email_status = email_data.get("status")
            elif isinstance(email_data, str):
                email_str = email_data
                email_status = person.get("email_status")
            
            if email_status:
                email_status = email_status.lower()
            
            if email_str and (email_status == "verified" or email_status == "valid"):
                logger.info(f"Successfully resolved verified email via Prospeo: {email_str}")
                return email_str.strip(), 1.0
            else:
                logger.info(f"Could not resolve a verified email for {linkedin_url} (email_status={email_status})")
                return None, None

        except requests.RequestException as e:
            logger.error(f"Prospeo email resolution failed for {linkedin_url}: {e}")
            raise
