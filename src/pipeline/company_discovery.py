import logging
from typing import List
from src.clients.ocean_client import OceanClient
from src.db import DatabaseManager

logger = logging.getLogger("outreach.pipeline.company_discovery")

def run_company_discovery(
    run_id: int,
    seed_domain: str,
    ocean_client: OceanClient,
    db: DatabaseManager
) -> int:
    """Orchestrates Stage 1 of the pipeline: finding lookalike companies."""
    logger.info("Starting Stage 1: Find Lookalike Companies")

    # Check database to see if we already have lookalike companies for this run
    existing_companies = db.get_companies(run_id)
    if existing_companies:
        logger.info(
            f"Stage 1 Checkpoint: Already discovered {len(existing_companies)} companies "
            "in a previous run. Skipping Ocean.io API call."
        )
        return len(existing_companies)

    try:
        # Call Ocean.io lookalike search
        lookalike_companies = ocean_client.find_lookalikes(seed_domain)
        
        # Format for database insertion
        companies_payload = []
        for company in lookalike_companies:
            companies_payload.append({
                "domain": company.domain,
                "name": company.name,
                "industry": company.industry,
                "employee_count": company.employee_count
            })

        # Save to database
        saved_count = db.save_companies(run_id, companies_payload)
        logger.info(f"Successfully saved {saved_count} new lookalike companies to state database.")
        
        return saved_count
        
    except Exception as e:
        logger.error(f"Stage 1: Company discovery failed: {e}")
        # We do not crash the pipeline; return 0 so next stages handle it gracefully
        return 0
