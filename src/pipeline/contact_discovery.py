import time
import logging
from src.clients.prospeo_client import ProspeoClient, DailyQuotaExhaustedError
from src.db import DatabaseManager

logger = logging.getLogger("outreach.pipeline.contact_discovery")

# Delay (seconds) between each Prospeo lookup to stay within rate limits
_PROSPEO_REQUEST_DELAY = 1.5

def run_contact_discovery(
    run_id: int,
    prospeo_client: ProspeoClient,
    db: DatabaseManager
) -> int:
    """Orchestrates Stage 2 of the pipeline: finding decision-makers for companies."""
    logger.info("Starting Stage 2: Find Decision Makers")

    # Re-queue any companies that failed in a previous run so they are retried
    db.reset_failed_companies(run_id)

    # Get companies that still need processing
    pending_companies = db.get_pending_companies(run_id)
    if not pending_companies:
        logger.info("Stage 2 Checkpoint: No pending companies. All lookalikes have been processed.")
        return 0

    logger.info(f"Processing {len(pending_companies)} pending lookalike companies for contact discovery.")
    total_new_contacts = 0

    for i, company in enumerate(pending_companies):
        company_id = company["id"]
        domain = company["domain"]
        company_name = company["name"]

        try:
            # Throttle: pause between requests to respect Prospeo rate limits
            if i > 0:
                time.sleep(_PROSPEO_REQUEST_DELAY)

            # Discover contacts for this company
            contacts = prospeo_client.find_decision_makers(domain)
            
            # Format and save contacts
            contacts_payload = []
            for contact in contacts:
                contacts_payload.append({
                    "full_name": contact.full_name,
                    "job_title": contact.job_title,
                    "linkedin_url": contact.linkedin_url
                })
                
            if contacts_payload:
                saved_count = db.save_contacts(company_id, contacts_payload)
                total_new_contacts += saved_count
                logger.info(f"Saved {saved_count} contacts for company {company_name} ({domain})")
            else:
                logger.info(f"No decision makers found for company {company_name} ({domain})")
                
            # Mark company as processed
            db.update_company_status(company_id, "processed")

        except DailyQuotaExhaustedError:
            # Quota is fully exhausted — no point trying remaining companies.
            # Reset this company back to pending so it's retried next run.
            db.update_company_status(company_id, "pending")
            logger.error(
                f"Aborting Stage 2 early: Prospeo daily quota exhausted. "
                f"Re-run the pipeline tomorrow when the quota resets. "
                f"Processed {i}/{len(pending_companies)} companies before hitting the limit."
            )
            break

        except Exception as e:
            logger.error(f"Failed to find contacts for company {company_name} ({domain}): {e}")
            # Mark as failed so we can see it in logs; will be reset to pending on next run
            db.update_company_status(company_id, "failed")
            continue

    logger.info(f"Stage 2 complete. Discovered {total_new_contacts} total new decision-maker contacts.")
    return total_new_contacts
