import logging
import requests
from src.utils.retry import api_retry_decorator

logger = logging.getLogger("outreach.brevo_client")

class BrevoClient:
    def __init__(self, api_key: str, sender_email: str, sender_name: str, api_url: str):
        self.api_key = api_key
        self.sender_email = sender_email
        self.sender_name = sender_name
        self.api_url = api_url

    @api_retry_decorator
    def send_email(self, recipient_email: str, recipient_name: str, subject: str, html_content: str) -> bool:
        """Sends an HTML transactional email to a recipient via Brevo API v3."""
        headers = {
            "api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        payload = {
            "sender": {
                "name": self.sender_name,
                "email": self.sender_email
            },
            "to": [
                {
                    "email": recipient_email.strip(),
                    "name": recipient_name.strip()
                }
            ],
            "subject": subject,
            "htmlContent": html_content
        }

        logger.info(f"Sending cold outreach email via Brevo to {recipient_name} ({recipient_email})")
        
        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=15.0
            )
            
            if response.status_code == 429:
                logger.warning("Brevo rate limit (429) hit. Backing off...")
                response.raise_for_status()
            elif response.status_code == 401 or response.status_code == 403:
                logger.error("Authentication failure with Brevo. Check BREVO_API_KEY.")
                response.raise_for_status()
                
            response.raise_for_status()
            data = response.json()
            
            # Successful responses typically contain a messageId
            message_id = data.get("messageId")
            logger.info(f"Email sent successfully. Brevo Message ID: {message_id}")
            return True

        except requests.RequestException as e:
            logger.error(f"Failed to send email via Brevo to {recipient_email}: {e}")
            raise
