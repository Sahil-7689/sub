import logging
import requests
from typing import Optional, Dict, Any, Tuple
from src.utils.retry import api_retry_decorator

logger = logging.getLogger("outreach.eazyreach_client")

class EazyreachClient:
    def __init__(self, api_key: str, api_url: str):
        self.api_key = api_key
        self.api_url = api_url

    @api_retry_decorator
    def resolve_email(self, linkedin_url: str) -> Tuple[Optional[str], Optional[float]]:
        """Resolves a LinkedIn URL to a verified work email and returns (email, confidence_score)."""
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        payload = {
            "linkedin_url": linkedin_url.strip()
        }

        logger.info(f"Resolving work email via Eazyreach for: {linkedin_url}")
        
        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=15.0
            )
            
            if response.status_code == 429:
                logger.warning("Eazyreach rate limit (429) hit. Backing off...")
                response.raise_for_status()
            elif response.status_code == 401 or response.status_code == 403:
                logger.error("Authentication failure with Eazyreach. Check EAZYREACH_API_KEY.")
                response.raise_for_status()
                
            response.raise_for_status()
            data = response.json()
            
            # Extract nested data if returned in a wrapper
            result_data = data
            if isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
                result_data = data["data"]
            
            email = None
            confidence = None
            is_verified = False

            if isinstance(result_data, dict):
                # Retrieve email
                for key in ["email", "work_email", "resolved_email"]:
                    if key in result_data and isinstance(result_data[key], str):
                        email = result_data[key].strip()
                        break
                
                # Retrieve confidence score
                for key in ["confidence_score", "confidence", "score", "accuracy"]:
                    if key in result_data:
                        try:
                            confidence = float(result_data[key])
                            break
                        except (ValueError, TypeError):
                            pass
                
                # Check verification status
                for key in ["verified", "is_verified", "status"]:
                    if key in result_data:
                        val = result_data[key]
                        if key in ["verified", "is_verified"]:
                            if isinstance(val, bool):
                                is_verified = val
                                break
                        elif key == "status":
                            if isinstance(val, str) and val.lower() in ["verified", "valid", "deliverable"]:
                                is_verified = True
                                break
                else:
                    # If verification flag isn't explicit but we have an email, check confidence score
                    if email and (confidence is None or confidence >= 0.7):
                        is_verified = True
            
            if is_verified and email:
                logger.info(f"Successfully resolved verified email: {email} (confidence: {confidence or 1.0})")
                return email, confidence or 1.0
            else:
                logger.info(f"Could not resolve a verified email for {linkedin_url} (is_verified={is_verified})")
                return None, None

        except requests.RequestException as e:
            logger.error(f"Eazyreach email resolution failed for {linkedin_url}: {e}")
            raise
