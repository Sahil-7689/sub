import logging
from typing import Any
from src.db import DatabaseManager

logger = logging.getLogger("outreach.pipeline.email_resolution")

def run_email_resolution(
    run_id: int,
    email_client: Any,
    db: DatabaseManager
) -> int:
    """Orchestrates Stage 3 of the pipeline: resolving LinkedIn URLs to work emails."""
    logger.info("Starting Stage 3: Resolve Work Emails")

    # Fetch contacts whose email resolution is pending
    pending_contacts = db.get_pending_contacts(run_id)
    if not pending_contacts:
        logger.info("Stage 3 Checkpoint: No pending contacts. All decision-makers resolved.")
        return 0

    resolver_name = email_client.__class__.__name__
    logger.info(f"Resolving emails for {len(pending_contacts)} pending contacts via {resolver_name}.")
    total_resolved = 0
    
    # Track unique emails discovered in this run to avoid duplicates
    existing_emails = set()
    # Populate existing resolved emails
    for contact in db.get_resolved_contacts_for_outreach(run_id):
        if contact["email"]:
            existing_emails.add(contact["email"].lower().strip())

    for contact in pending_contacts:
        contact_id = contact["id"]
        linkedin_url = contact["linkedin_url"]
        full_name = contact["full_name"]
        company_name = contact["company_name"]

        try:
            # Call API to resolve email
            email, score = email_client.resolve_email(linkedin_url)
            
            if email:
                email_clean = email.lower().strip()
                # Check for duplicate email in this run
                if email_clean in existing_emails:
                    logger.info(f"Duplicate email detected for {full_name} ({email_clean}). Skipping record.")
                    db.update_contact_email(contact_id, None, None, "invalid")
                    continue
                
                # Add to unique set and save to DB
                existing_emails.add(email_clean)
                db.update_contact_email(contact_id, email, score, "resolved")
                total_resolved += 1
                logger.info(f"Resolved email for {full_name} at {company_name}: {email}")
            else:
                logger.info(f"{resolver_name} could not resolve a verified email for {full_name} ({linkedin_url})")
                db.update_contact_email(contact_id, None, None, "invalid")

        except Exception as e:
            logger.error(f"Failed resolving email for {full_name}: {e}")
            # Mark as failed so we log and skip, preventing crashes
            db.update_contact_email(contact_id, None, None, "failed")
            continue

    logger.info(f"Stage 3 complete. Resolved {total_resolved} verified work emails.")
    return total_resolved
