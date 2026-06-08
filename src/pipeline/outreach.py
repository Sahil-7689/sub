import logging
import time
import os
from src.clients.brevo_client import BrevoClient
from src.db import DatabaseManager

logger = logging.getLogger("outreach.pipeline.outreach")

def load_template(template_path: str) -> str:
    """Loads email HTML template from file."""
    if not os.path.exists(template_path):
        # Fallback inline HTML template if file is missing
        logger.warning(f"Email template file not found at {template_path}. Using fallback template.")
        return """
        <html>
        <body>
            <p>Hi {name},</p>
            <p>I noticed your work as {title} at {company}. I'd love to connect and share how we can help you scale.</p>
            <p>Best regards,<br/>{sender_name}</p>
        </body>
        </html>
        """
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()

def run_outreach(
    run_id: int,
    brevo_client: BrevoClient,
    db: DatabaseManager,
    template_path: str = "email_template.html",
    delay_seconds: float = 2.0
) -> int:
    """Orchestrates Stage 4 of the pipeline: sending personalized cold emails."""
    logger.info("Starting Stage 4: Personalized Outreach")

    # Get contacts with resolved/verified emails that haven't received outreach yet
    contacts_to_email = db.get_resolved_contacts_for_outreach(run_id)
    if not contacts_to_email:
        logger.info("Stage 4 Checkpoint: No emails to send. All resolved contacts have received outreach.")
        return 0

    logger.info(f"Loaded {len(contacts_to_email)} contacts for personalized cold-outreach.")
    
    # Load HTML email template
    html_template = load_template(template_path)
    sent_count = 0

    for contact in contacts_to_email:
        contact_id = contact["id"]
        email = contact["email"]
        full_name = contact["full_name"]
        job_title = contact["job_title"]
        company_name = contact["company_name"]

        # Parse first name for friendly personalization
        first_name = full_name.split(" ")[0] if full_name else "there"

        personalized_html = (
            html_template.replace("{name}", full_name)
                         .replace("{first_name}", first_name)
                         .replace("{title}", job_title)
                         .replace("{company}", company_name)
                         .replace("{sender_name}", brevo_client.sender_name)
        )

        subject = f"Connecting with {company_name}"

        try:
            # Send email via Brevo
            success = brevo_client.send_email(
                recipient_email=email,
                recipient_name=full_name,
                subject=subject,
                html_content=personalized_html
            )
            
            if success:
                db.update_contact_outreach(contact_id, "sent")
                sent_count += 1
                logger.info(f"Outreach sent successfully to {full_name} ({email})")
            else:
                db.update_contact_outreach(contact_id, "failed")
                logger.warning(f"Outreach failed for {full_name} ({email})")

        except Exception as e:
            logger.error(f"Failed sending outreach email to {full_name} ({email}): {e}")
            db.update_contact_outreach(contact_id, "failed")
            # Skip and continue, ensuring robustness
            continue

        # Throttling delay between sends to avoid spam filters/rate limits
        if delay_seconds > 0:
            time.sleep(delay_seconds)

    logger.info(f"Stage 4 complete. Successfully sent {sent_count} cold outreach emails.")
    return sent_count
